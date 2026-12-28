"""
Dataset and model tools (CSE499B): fetch, info, split, train, predict.

The work happens in ``reflex.ml.worker`` in a separate process, so the kill switch
and the time limit can stop it. Every file the tools create is new (nothing is
overwritten) and "undo that" moves it to the recoverable trash.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from reflex.core.context import Cancelled
from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register
from reflex.tools.web import park, safe_name


class WorkerError(Exception):
    pass


def run_worker(op: str, ctx, **args) -> dict:
    """Run one operation in the worker process, relaying progress; stoppable.

    ``out`` / ``model_out`` are always new paths, so whatever a stopped or failed run
    left there is removed: a half-written split must not look finished.
    """
    created = args.get("out") if op != "info" else None
    created = created or args.get("model_out")
    try:
        return _run(op, ctx, args)
    except BaseException:
        if created and Path(created).is_dir():
            shutil.rmtree(created, ignore_errors=True)
        elif created:
            Path(created).unlink(missing_ok=True)
        raise


_idle: list[tuple[subprocess.Popen, queue.Queue, threading.Thread]] = []  # warm, reused


def spawn_worker(module: str) -> tuple[subprocess.Popen, queue.Queue, threading.Thread]:
    """Start ``python -m module`` with its output lines arriving on a queue."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flash under the GUI
    proc = subprocess.Popen([sys.executable, "-m", module], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                            encoding="utf-8", creationflags=flags,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    lines: queue.Queue = queue.Queue()

    def pump() -> None:
        for line in proc.stdout:
            lines.put(line.rstrip("\n"))
        lines.put(None)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    return proc, lines, reader


def _run(op: str, ctx, args: dict) -> dict:
    """Send one request to a warm worker (importing pandas costs about 1.5 s once).

    Only a worker that answered is kept; Stop, a time-out or an error kills it.
    """
    try:
        proc, lines, reader = _idle.pop()
    except IndexError:
        proc, lines, reader = spawn_worker("reflex.ml.worker")
    if proc.poll() is not None:
        proc, lines, reader = spawn_worker("reflex.ml.worker")
    deadline = time.monotonic() + ctx.config.task_timeout_s
    answered = False
    try:
        proc.stdin.write(json.dumps({"op": op, "args": args}) + "\n")
        proc.stdin.flush()
        while True:
            if ctx.cancelled():
                raise Cancelled()
            if time.monotonic() > deadline:
                raise WorkerError("stopped: it ran longer than the time limit")
            try:
                line = lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                raise WorkerError("the worker process ended without a result")
            kind, _, rest = line.partition(" ")
            if kind == "PROGRESS":
                ctx.progress(rest)
            elif kind == "RESULT":
                answered = True
                return json.loads(rest)
            elif kind == "ERROR":
                raise WorkerError(rest)
    finally:
        if answered:
            _idle.append((proc, lines, reader))
        else:
            proc.kill()
            proc.wait()
            # A venv python.exe is a launcher: its child dies a moment later. The pipe
            # closes only then, so cleaning up before this could miss a late write.
            reader.join(timeout=10)


def _free(path: Path) -> Path:
    """``path``, or a numbered sibling if it exists: results are never overwritten."""
    target, n = path, 1
    while target.exists():
        target, n = path.with_name(f"{path.stem} ({n}){path.suffix}"), n + 1
    return target


def _result(out: dict, created: str | None = None) -> ToolResult:
    return ToolResult(output=out, message=out["summary"],
                      inverse={"path": created} if created else None)


def _undo(inverse: dict, ctx) -> None:
    park(Path(inverse["path"]), ctx)


def _verify_created(args, result, ctx) -> bool:
    return Path(result.output["path"]).exists()


class FetchArgs(BaseModel):
    name: str = Field(description="iris, wine, breast_cancer, digits, diabetes or an OpenML name")
    folder: str = Field(default="~/Downloads", description="Where to save the CSV")


@register("data.fetch", "Get a public dataset by name and save it as CSV.", FetchArgs,
          risk=Risk.CONFIRM, verify=_verify_created, undo=_undo, outputs=["path", "target"])
def fetch(args: FetchArgs, ctx) -> ToolResult:
    folder = ctx.resolve(args.folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = str(_free(folder / f"{safe_name(args.name).lower()}.csv"))
    return _result(run_worker("fetch", ctx, name=args.name, out=out), out)


class InfoArgs(BaseModel):
    path: str = Field(description="CSV, TSV or JSON file")


@register("data.info", "Show rows, columns, types and missing values of a dataset.", InfoArgs,
          outputs=["path", "rows", "columns", "summary"])
def info(args: InfoArgs, ctx) -> ToolResult:
    return _result(run_worker("info", ctx, path=str(ctx.resolve(args.path))))


class SplitArgs(BaseModel):
    path: str = Field(description="Table file, or a folder with one sub-folder per class")
    train: float = Field(default=0.7, ge=0, le=1)
    val: float = Field(default=0.15, ge=0, le=1)
    test: float = Field(default=0.15, ge=0, le=1)
    stratify: str | None = Field(default=None, description="Label column to keep balanced")
    seed: int = 42
    out: str | None = Field(default=None, description="Output folder (optional)")

    @model_validator(mode="after")
    def _sums_to_one(self):
        usual = {"train": 0.7, "val": 0.15, "test": 0.15}
        left_out = [name for name in usual if name not in self.model_fields_set]
        if left_out:  # "80% train and 20% test" leaves nothing for val
            given = sum(getattr(self, n) for n in usual if n not in left_out)
            rest = max(0, round(1 - given, 6))
            for name in left_out:
                setattr(self, name, rest * usual[name] / sum(usual[n] for n in left_out))
        if self.train <= 0 or abs(self.train + self.val + self.test - 1) > 0.001:
            raise ValueError("train, val and test must add up to 1 and train must be above 0")
        return self


@register("data.split", "Split a dataset into train, validation and test sets.", SplitArgs,
          verify=_verify_created, undo=_undo, outputs=["path", "counts"])
def split(args: SplitArgs, ctx) -> ToolResult:
    source = ctx.resolve(args.path)
    if not source.exists():
        return ToolResult(ok=False, message=f"{args.path} does not exist")
    out = _free(ctx.resolve(args.out) if args.out else source.parent / f"{source.stem}_split")
    if source.is_dir() and out.is_relative_to(source):
        return ToolResult(ok=False, message="The output folder cannot be inside the dataset")
    done = run_worker("split", ctx, path=str(source), out=str(out), train=args.train,
                      val=args.val, test=args.test, stratify=args.stratify, seed=args.seed)
    return _result(done, str(out))


class TrainArgs(BaseModel):
    path: str = Field(description="Split folder from data.split, or one table file")
    target: str | None = Field(default=None, description=(
        "Column to predict. After data.fetch pass \"$s1.target\" (s1 = the fetch step)"))
    model: str = Field(default="auto", description=(
        "auto, linear, random_forest, gradient_boosting, knn, decision_tree, svm, "
        "neural_net, naive_bayes or kmeans"))
    clusters: int = Field(default=3, ge=2, le=100, description="Only for kmeans")
    seed: int = 42
    model_out: str | None = Field(default=None, description="Where to save the model")


def _manifest(ctx) -> Path:
    return ctx.config.data_dir / "models.json"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _known_models(ctx) -> list[str]:
    try:
        return json.loads(_manifest(ctx).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


@register("data.train", "Train and evaluate a machine-learning model on a dataset.", TrainArgs,
          verify=_verify_created, undo=_undo, outputs=["path", "score", "summary"])
def train(args: TrainArgs, ctx) -> ToolResult:
    source = ctx.resolve(args.path)
    if not source.exists():
        return ToolResult(ok=False, message=f"{args.path} does not exist")
    default = (source if source.is_dir() else source.parent) / "model.joblib"
    out = _free(ctx.resolve(args.model_out) if args.model_out else default)
    done = run_worker("train", ctx, path=str(source), model_out=str(out), target=args.target,
                      model=args.model, clusters=args.clusters, seed=args.seed)
    with ctx.lock:
        _manifest(ctx).write_text(json.dumps(_known_models(ctx) + [_digest(out)]),
                                  encoding="utf-8")
    return _result(done, str(out))


class PredictArgs(BaseModel):
    model: str = Field(description="Model file saved by data.train")
    path: str = Field(description="Table with the same feature columns")
    out: str | None = Field(default=None, description="Where to save the predictions")


@register("data.predict", "Run a trained model on new rows and save the predictions.",
          PredictArgs, verify=_verify_created, undo=_undo, outputs=["path", "rows"])
def predict(args: PredictArgs, ctx) -> ToolResult:
    model, source = ctx.resolve(args.model), ctx.resolve(args.path)
    if not model.is_file() or _digest(model) not in _known_models(ctx):
        # Loading a model file can run code, so only files Reflex wrote are loaded.
        return ToolResult(ok=False, message="Only models trained by Reflex can be loaded")
    out = _free(ctx.resolve(args.out) if args.out
                else source.with_name(f"{source.stem}_predictions.csv"))
    done = run_worker("predict", ctx, model=str(model), path=str(source), out=str(out))
    return _result(done, str(out))
