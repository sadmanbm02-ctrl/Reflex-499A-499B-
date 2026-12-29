"""
The process that does the heavy data work (CSE499B).

``python -m reflex.ml.worker`` reads one ``{"op": ..., "args": {...}}`` per line from stdin and
prints ``PROGRESS <text>`` lines, then one ``RESULT <json>`` or ``ERROR <text>`` line. A separate
process means the kill switch can stop a long training run at once, and pandas and
scikit-learn never slow down the start of Reflex itself.
"""

from __future__ import annotations

import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

READERS = {".csv": {}, ".tsv": {"sep": "\t"}, ".txt": {"sep": None, "engine": "python"}}
BUILTIN = ("iris", "wine", "breast_cancer", "digits", "diabetes")  # ship with scikit-learn


def progress(text: str) -> None:
    print("PROGRESS " + text, flush=True)


def load(path: str):
    """A table from CSV / TSV / JSON. Pickles are refused: loading one can run code."""
    import pandas as pd

    p = Path(path)
    ext = p.suffix.lower()
    if ext in READERS:
        frame = pd.read_csv(p, **READERS[ext])
    elif ext in (".json", ".jsonl"):
        frame = pd.read_json(p, lines=ext == ".jsonl")
    else:
        raise ValueError(f"Cannot read {ext or 'this'} files; use CSV, TSV, JSON or JSONL")
    if frame.empty:
        raise ValueError(f"{p.name} has no rows")
    return frame


def fetch(name: str, out: str) -> dict:
    """A named dataset as CSV: built into scikit-learn, otherwise from openml.org."""
    from sklearn import datasets

    key = name.strip().lower().replace(" ", "_").replace("-", "_")
    if key in BUILTIN:
        bunch = getattr(datasets, f"load_{key}")(as_frame=True)
        frame, target = bunch.frame, "target"
    else:
        progress(f"downloading '{name}' from openml.org")
        bunch = datasets.fetch_openml(name.strip(), as_frame=True,
                                      data_home=str(Path(tempfile.gettempdir()) / "reflex-openml"))
        frame = bunch.frame
        target = bunch.target_names[0] if bunch.target_names else ""
    frame.to_csv(out, index=False)
    return {"path": out, "rows": len(frame), "columns": list(map(str, frame.columns)),
            "target": str(target),
            "summary": f"{len(frame)} rows, {frame.shape[1]} columns, target '{target}'"}


def info(path: str) -> dict:
    frame = load(path)
    missing = {str(c): int(n) for c, n in frame.isna().sum().items() if n}
    types = {str(c): str(t) for c, t in frame.dtypes.items()}
    head = ", ".join(f"{c}:{t}" for c, t in list(types.items())[:12])
    return {"path": path, "rows": len(frame), "columns": list(types), "types": types,
            "missing": missing,
            "summary": f"{len(frame)} rows x {len(types)} columns ({head}); "
                       f"{sum(missing.values())} missing values"}


def _cut(items: list, ratios: dict[str, float]) -> dict[str, list]:
    """Cut a shuffled list by ratio; the last part takes the rounding remainder."""
    names = [n for n, r in ratios.items() if r > 0]
    out, start = {}, 0
    for i, name in enumerate(names):
        end = len(items) if i == len(names) - 1 else start + round(ratios[name] * len(items))
        out[name], start = items[start:end], end
    return out


def split(path: str, out: str, train: float, val: float, test: float,
          stratify: str | None, seed: int) -> dict:
    """Split a table, or a folder of class sub-folders (images), into train / val / test."""
    ratios = {"train": train, "val": val, "test": test}
    source, target = Path(path), Path(out)
    rng = random.Random(seed)
    counts = dict.fromkeys((n for n, r in ratios.items() if r > 0), 0)
    if source.is_dir():
        classes = [d for d in sorted(source.iterdir()) if d.is_dir()]
        groups = [(d.name, d) for d in classes] or [("", source)]
        for label, folder in groups:
            files = sorted(f for f in folder.iterdir() if f.is_file())
            rng.shuffle(files)
            for part, chosen in _cut(files, ratios).items():
                dest = target / part / label
                dest.mkdir(parents=True, exist_ok=True)
                for f in chosen:
                    shutil.copy2(f, dest / f.name)
                counts[part] += len(chosen)
            progress(f"split {label or source.name}: {len(files)} files")
    else:
        frame = load(path)
        if stratify and stratify not in frame.columns:
            raise ValueError(f"No column '{stratify}' to stratify by")
        labels = frame[stratify].astype(str) if stratify else [""] * len(frame)
        groups: dict[str, list[int]] = {}
        for i, label in enumerate(labels):
            groups.setdefault(label, []).append(i)
        parts: dict[str, list[int]] = {n: [] for n in counts}
        for rows in groups.values():
            rng.shuffle(rows)
            for part, chosen in _cut(rows, ratios).items():
                parts[part] += chosen
        target.mkdir(parents=True, exist_ok=True)
        for part, rows in parts.items():
            frame.iloc[sorted(rows)].to_csv(target / f"{part}.csv", index=False)
            counts[part] = len(rows)
    sizes = ", ".join(f"{n} {c}" for n, c in counts.items())
    return {"path": out, "counts": counts, "total": sum(counts.values()), "summary": sizes}


def _models(task: str, seed: int) -> dict:
    from sklearn import ensemble, linear_model, naive_bayes, neighbors, neural_network, svm, tree

    kind = "Classifier" if task == "classification" else "Regressor"
    models = {
        "linear": (linear_model.LogisticRegression(max_iter=2000)
                   if task == "classification" else linear_model.Ridge()),
        "random_forest": getattr(ensemble, f"RandomForest{kind}")(random_state=seed, n_jobs=-1),
        "gradient_boosting": getattr(ensemble, f"HistGradientBoosting{kind}")(random_state=seed),
        "knn": getattr(neighbors, f"KNeighbors{kind}")(),
        "decision_tree": getattr(tree, f"DecisionTree{kind}")(random_state=seed),
        "svm": svm.SVC() if task == "classification" else svm.SVR(),
        "neural_net": getattr(neural_network, f"MLP{kind}")(max_iter=500, random_state=seed),
    }
    if task == "classification":
        models["naive_bayes"] = naive_bayes.GaussianNB()
    return models


def _pipeline(frame, estimator):
    """Imputing, scaling and encoding are fitted on the training rows only (no leakage)."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    numeric = list(frame.select_dtypes("number").columns)
    other = [c for c in frame.columns if c not in numeric]
    encode = OneHotEncoder(handle_unknown="ignore", max_categories=50, sparse_output=False)
    prepare = ColumnTransformer([
        ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), numeric),
        ("cat", make_pipeline(SimpleImputer(strategy="most_frequent"), encode), other)])
    return make_pipeline(prepare, estimator)


def train(path: str, model_out: str, target: str | None, model: str, clusters: int,
          seed: int) -> dict:
    """Train on a split folder (train/val/test.csv) or on one file (split 70/15/15 here)."""
    import joblib
    from sklearn import metrics
    from sklearn.cluster import KMeans

    source = Path(path)
    if source.is_dir():
        if not (source / "train.csv").is_file():
            raise ValueError("Training needs a table split (train.csv); image folders are "
                             "split only")
        parts = {n: load(str(source / f"{n}.csv")) for n in ("train", "val", "test")
                 if (source / f"{n}.csv").is_file()}
    else:
        frame = load(path).sample(frac=1, random_state=seed)
        parts = _cut(frame, {"train": 0.7, "val": 0.15, "test": 0.15})
    first = parts["train"]

    if model == "kmeans":
        pipe = _pipeline(first, KMeans(n_clusters=clusters, n_init=10, random_state=seed))
        labels = pipe.fit_predict(first)
        score = float(metrics.silhouette_score(pipe[0].transform(first), labels,
                                               sample_size=min(len(first), 5000),
                                               random_state=seed))
        joblib.dump(pipe, model_out)
        return {"path": model_out, "model": "kmeans", "score": score, "metrics": {},
                "summary": f"k-means, {clusters} clusters, silhouette {score:.3f}"}

    target = target or ("target" if "target" in first.columns else str(first.columns[-1]))
    if target not in first.columns:
        raise ValueError(f"No column '{target}'. Columns: {', '.join(map(str, first.columns))}")
    parts = {n: f.dropna(subset=[target]) for n, f in parts.items()}
    first = parts["train"]
    y = first[target]
    numeric = y.dtype.kind in "if"
    task = "regression" if numeric and y.nunique() > 20 else "classification"
    models = _models(task, seed)
    if model != "auto" and model not in models:
        raise ValueError(f"Unknown model '{model}'. Choose: auto, kmeans, {', '.join(models)}")
    names = ["linear", "random_forest", "gradient_boosting", "knn"] if model == "auto" else [model]

    def split_xy(frame):
        return frame.drop(columns=[target]), frame[target]

    def score_of(pipe, frame) -> dict:
        x, truth = split_xy(frame)
        guess = pipe.predict(x)
        if task == "classification":
            return {"accuracy": float(metrics.accuracy_score(truth, guess)),
                    "f1_macro": float(metrics.f1_score(truth, guess, average="macro"))}
        return {"r2": float(metrics.r2_score(truth, guess)),
                "mae": float(metrics.mean_absolute_error(truth, guess)),
                "rmse": float(metrics.root_mean_squared_error(truth, guess))}

    key = "accuracy" if task == "classification" else "r2"
    choose_on = parts.get("val")
    if choose_on is None or choose_on.empty:
        choose_on = first  # no validation part: say so instead of peeking at the test part
    best_name, best_pipe, best_value, tried = "", None, float("-inf"), {}
    for name in names:
        progress(f"training {name} ({task}, {len(first)} rows)")
        x, truth = split_xy(first)
        pipe = _pipeline(x, models[name]).fit(x, truth)
        tried[name] = value = score_of(pipe, choose_on)[key]
        if value > best_value:
            best_name, best_pipe, best_value = name, pipe, value
    test = parts.get("test")
    fallback = "training" if choose_on is first else "validation"  # never call train rows val
    final_on = "test" if test is not None and not test.empty else fallback
    results = score_of(best_pipe, test if final_on == "test" else choose_on)
    joblib.dump(best_pipe, model_out)
    shown = ", ".join(f"{k} {v:.3f}" for k, v in results.items())
    return {"path": model_out, "model": best_name, "task": task, "target": target,
            "score": results[key], "metrics": results, "validation": tried,
            "summary": f"{best_name} ({task} of '{target}'): {final_on} {shown}"}


def predict(model: str, path: str, out: str) -> dict:
    import joblib

    pipe = joblib.load(model)  # the caller checked that Reflex itself wrote this file
    frame = load(path)
    wanted = list(pipe.feature_names_in_)
    frame["prediction"] = pipe.predict(frame[wanted])
    frame.to_csv(out, index=False)
    return {"path": out, "rows": len(frame), "summary": f"{len(frame)} predictions"}


OPS = {"fetch": fetch, "info": info, "split": split, "train": train, "predict": predict}


def main() -> None:
    for line in sys.stdin:  # one request per line, until Reflex closes the pipe
        request = json.loads(line)
        try:
            print("RESULT " + json.dumps(OPS[request["op"]](**request["args"])), flush=True)
        except ImportError as exc:
            print(f'ERROR {exc}. Install with: pip install "reflex-desktop[ml]"', flush=True)
        except Exception as exc:
            print(f"ERROR {type(exc).__name__}: {' '.join(str(exc).split())[:300]}", flush=True)


if __name__ == "__main__":
    main()
