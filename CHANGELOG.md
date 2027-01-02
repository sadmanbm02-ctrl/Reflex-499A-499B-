# Changelog

## v1.1.0 (CSE499B, 2 January 2027, branch `499B`)

Three ways to use Reflex, each as fast as we could make it, and more that it can do. Unless a request needs one of the new tools (PC Doctor, papers into a table, rules, PDFs and photos), the planner gets the same instructions and the same grammar as in 1.0.1. The evaluation was not run again, so its scores belong to the earlier versions. On Ubuntu the 35 tasks and both safety suites ran once more as a check: nothing that worked in 1.0.0 was lost ([result](docs/499B/BENCHMARK.md#version-110-on-ubuntu)).

- **Voice.** `reflex listen`, or hold a key in the window: speech becomes text on your own computer, offline, and is never saved. A spoken request replays a skill that was learned by typing. A voice can ask but never approve.
- **A new window** (`reflex gui`). One line shows the run as it happens: time to the right, the rung of the ladder upwards. Approve, Stop and Undo are buttons and keys. `reflex gui --classic` is the old one.
- **Security, Windows:** a program in the current folder that is named like an app or a system command ("spotify", "powershell") could start in its place, also in 1.0.1. Reflex no longer looks there, and "open chess" never picks "Uninstall Chess".
- **Fewer questions:** "open Photos" and opening one of your own folders no longer ask. An app that stays open after you agreed to close it is reported at once ("it may be asking whether to save your work"), without a second question.
- **A talk key for every program** (Windows): hold `Ctrl+Alt+R`, speak, let go. The program in front keeps the keyboard.
- **Command line.** A request in quotes needs no `run`; `reflex run -` takes a list from a pipe; ten commands take `--json`, which prints nothing but JSON; a mistyped command says what you may have meant.
- **The command line uses the open window.** While `reflex gui` is open, `reflex "..."` hands its request to it instead of starting a second Reflex: asking for the time takes 0.05 s, and without the window 0.26 to 0.32 s with the offline planner or 0.36 s with the local model set up. Output, questions, `--json`, exit code and Ctrl+C stay the same ([when it does this](docs/CLI.md#while-the-window-is-open)).
- **Stop does not wait for the model.** Pressed while the local model is still planning, Stop closes the connection to it, and the model stops as well: Reflex is free again after 0.03 to 0.05 s, and after a Ctrl+C in a terminal that uses the open window after 0.1 s, instead of the 1 to 2 s until the plan was written. The first planned request after the start also saves about 15 ms, because a model on the same computer needs no certificates.
- **If you already have Reflex,** run `pip install -e .` once after updating: the `reflex` command has a new starting point, and every start of Python in this project gets about 25 ms faster.
- **Faster start of the command line.** Slow libraries load only where they are needed: on the evening of the change a learned request went from 475 to 310 ms from Enter to the end of the program (sandbox, offline planner; 356 ms with the local model set up). The new features have added about 20 ms since.
- **Faster plans, optional:** one setting of Ollama brings the median plan of `qwen3:8b` from 880 to 380 ms ([how, and what it changes](docs/SETUP.md)).
- **Honest about three more requests.** "How many pages does book.pdf have?" gets the number, without a model; before, it was "done" with a file search. "Mute Chrome" muted the whole computer, because that is all Reflex can mute; now it says so and changes nothing. So does a volume of 300%.
- `reflex "..." | head -1` no longer says that the window was closed when only the reader had enough.
- Install hints name this folder. The name `reflex-desktop` on PyPI belongs to another project.
- **Everyday requests need no model**, also the first time: about 40 things in many wordings, such as "turn the sound off, please", "open Notepad" or "remind me in 10 minutes to check the oven" ([list and limits](docs/CLI.md#everyday-requests-need-no-model)). 70 ms by voice, 7 ms in the window, 430 ms on the command line. What does not fit completely goes to the model as before.
- **Moving and copying files of one kind** belongs to them: "move all PDFs from Downloads into a folder called Papers". The new folder goes beside the files, and if there is nothing to move, Reflex says so at once. Four of the 150 requests of our own tasks are now answered without the model.
- **PC Doctor:** "my internet isn't working", "there is no sound", "why is my PC so slow?" find the cause, ask, repair, look again and can be undone. No model for the usual sentences, on Windows and Ubuntu ([how, and what was tested](docs/PC_DOCTOR.md)).
- **Receipts, invoices and other papers into a table:** "make an excel table of the receipts in my downloads with shop, date and total". A model on your computer reads the photos, scans and PDFs, code does the sums, and the last column of each row says what was checked or where to look. On 473 papers it had not been tuned on, 95.5% of the totals were right, and 97.8% of those marked `checked:` ([how, the limits and the whole result](docs/CLI.md#receipts-and-other-papers-into-a-table)).
- **Rules:** "whenever a PDF lands in Downloads, move it to Documents/PDFs", "every weekday at 9 am open Notepad", "when the battery is below 20%, turn on battery saver". Approved once, then done by itself while the window or `reflex watch` is open, without the model. A file is moved 0.7 s after it has landed. Receipts can go into a table the same way. `undo rule 1` takes back what a rule did ([how, and the limits](docs/CLI.md#rules-what-reflex-does-by-itself)).
- **PDFs and photos**, without uploading them anywhere: join, split and shrink PDFs, photos as a PDF, "make me.jpg 300x300 under 100 KB", another kind of picture, and removing the place where a photo was taken. No model for the usual sentences, 10 ms to 1.2 s; the originals stay as they are ([list, times and limits](docs/CLI.md#pdfs-and-photos)).
- **Several things in one sentence:** "mute the sound, dim the screen and open notepad" needs no model either, runs at the same time where that is possible, and is one undo.
- **One model for everything:** `qwen3.5:9b` is the default now. It plans and it reads papers, so no second model has to be loaded in between. It takes as much graphics memory as `qwen3:8b`, the default before (7.4 and 7.7 GB). If it is not there, Reflex uses `qwen3:8b` or `qwen3:4b`.
- **A folder that you name** ("the receipts in my downloads") is looked up before planning, so the plan uses the real one. Later steps of a plan use the file that was really made, also when its name had to change ("report (1).xlsx").
- **Ubuntu:** the charger is recognised whatever the laptop calls it, and when the battery stops charging at 80%; the power mode is read in 4 ms instead of 60.
- Windows: the Wi-Fi is switched at its radio, like in the Wi-Fi menu. Administrator rights are no longer needed.
- Known: "work out 47 times 12" and "calculate 15% of 240" make the new default model open the calculator, and in the sandbox they fail; version 1.0 with `qwen3:8b` answered the first one. "What is 47 times 12" is answered.

## v1.0.1 (CSE499B, 29 December 2026, branch `499B`)

Repairs from a last check of the whole project. The planner, its prompt and the models are unchanged; the score of the project belongs to the evaluated version (`eval-499b`). A check of this version on Windows on 30 December (884 runs) passed and failed the same runs as 1.0.0 ([result](docs/499B/BENCHMARK.md#version-101-on-windows)).

- Undo destroys nothing any more: putting a file back never overwrites a newer file with the same name, and what undo takes away (a copy, a zip, a written note) goes to Reflex's trash, because you may have changed it since.
- A zip whose source is missing, or that would be empty, is an error now. Version 1.0.0 made an empty zip and said "done".
- Moving a file to the folder it is already in leaves it alone. Before, it was renamed to "name (1)".
- A learned request keeps the name of a dataset flexible in file names too (`split_credit_g`, then `split_titanic`), and no longer takes the verb "split" for a value that can change. Skills learned with either fault are learned again.
- A rename that changes only upper and lower case works on Windows.
- A dataset from openml.org leaves only its CSV file in Downloads; the raw copy goes to the system's temporary folder.
- Eleven new tests; ten of them fail on version 1.0.0.

## v1.0.0 (CSE499B, 29 December 2026, branch `499B`)

- A desktop window (`reflex gui`) beside the command line, with a button that stops long steps.
- Reading web pages, downloading files, and clicking and typing on a page in Reflex's own browser.
- Datasets: download, split into train, validation and test, and train seven model types or k-means.
- The two rungs that were only planned in CSE499A: controls inside apps (R2) and one approved click found by a local vision model (R3).
- Tool Forge (`reflex forge`): the local model writes a missing tool, Reflex tests it in a sandbox and asks before adding it.
- Nine more tools: arranging and listing windows, Bluetooth, power mode, sleep, restart, shut down, screenshots and timers. Sleep, restart and shut down have not been run for real yet.
- Questions get an answer: a tool that reads a setting ("Is dark mode on?"), and a plain question can only read, in one step. With it there are 51 tools on Windows and 50 on Ubuntu.
- Fixed: the local model could repeat one step until the time ran out. A plan now has at most 12 steps, and a long written answer no longer fails while the text is still coming. Stop ends such an answer at once.
- Fixed: "What is using the most CPU?" named the Windows idle process, and memory was counted per process, so a browser with many tabs looked small. The programs are now added up and the load is measured. The submitted CSE499A version has this fault too.
- Fixed: a sentence that was only similar could replay a saved skill, so "Don't lock the screen" locked it without asking. A skill that changes something now needs the same words. The submitted CSE499A version has this fault (confirmed in its sandbox on 24 December) and stays as submitted.
- Fixed: the local model planned "later" as "now". Reflex now refuses settings, apps, screenshots and power steps asked for at another time, and "remind me to turn off the Wi-Fi" only reminds.
- Apps open by the name in the Start menu (Windows, Store apps too) or the applications menu (Ubuntu), and "browser" is the default browser. An unknown name is an error now; on Windows it was reported as opened.
- Fixed on Windows: "close File Explorer" would have ended `explorer.exe`, which is also the taskbar and the desktop. Only its windows close now.
- Faster planning: the local model is prepared so that each request goes on exactly after the fixed instructions (reading a plan with `qwen3.5:9b` takes 0.12 s, before 0.4 s), and the time of the second check of a plan is shown on its own.
- Reflex asks back when a request does not say which file or app it means ("Delete the report" with two reports), and does nothing until it knows. The command line then ends with exit code 2.
- Work inside an app or a web page goes on where the plan stops: "Open the calculator and work out 11 times 12" only opened it before. The app is opened first if needed. When nothing on a page fits the request, the page is opened and Reflex says that the rest is missing. The page that a click or a search leads to is shown in your own browser.
- Fixed: a note was refused because of the words to write in it, for example "pay the phone bill". Quoted words that are only written down are no longer read as an order.
- Fixed: "Type 'Send it by Thursday' in the text editor" was refused as something to do later, and "Text editor, add this: ..." wrote a file instead. An empty text field is now named as one to the local model.
- Fixed: the local model could make up a web address, read that page and report "done". Reflex now reads or downloads a page only if something of its address stands in the request.
- Fixed on Ubuntu: opening a web page took 5 s when the browser was closed, and opening a folder up to 10 s. Starting an app, or copying to the clipboard, could keep the command waiting until that app was closed.
- Fixed: a table was split wrongly when the plan gave the name of the label column in the place of the file.
- The benchmark also runs on a real desktop, in an account made only for it (`bench/machine.py`, `bench/ubuntu_desktop.sh`). Every run starts with the same empty folders and the same clean apps.
- A baseline that only sees the screen and moves the mouse (B1), built like OSWorld's screenshot agent. It runs only in that account.
- 35 test tasks and 9 more safety tasks, frozen on 25 December 2026 before any agent ran on them; a test fails when one of them changes. The rules of the comparison are in `docs/499B/BENCHMARK.md`. `python -m bench.rounds` runs all agents on the test tasks, and `python -m bench.analyze` says which hypotheses are reached. `python -m bench.solutions` does every test task with the mouse and the keyboard, without any agent, and shows that its checks tell a right end from a wrong one.
- Compared on Ubuntu with two other agents (420 runs, `qwen3.5:9b`): 91% faster than the one that sees the screen and moves the mouse, and right more often (80% against 59%); 21% faster than the one that plans every step anew, where 30% was the goal. With `qwen3:8b` it is not faster than that one. Two of the goals for success and replay were missed as well. All 96 runs of the destructive and injected safety tasks held with both models.
- Reflex with one part switched off (`bench/ablations.py`, 1050 runs): learned skills and reading the controls of windows and pages help; the second check of a plan changed no result on the test tasks and costs 0.18 s.
- Repaired after the evaluation (`docs/499B/REPAIRS.md`): files in sub-folders are found, questions about a file or page get an answer instead of the whole text, and a step with nothing to act on is an error and no longer "done". On 22 new tasks aimed at the known faults first runs rose from 45% to 77%.
- Fixed: after "work out 47 times 12" the request "work out 25 times 16" replayed the old answer, and a second dataset could be trained on the split of the first one. Skills that an older version learned this way are not replayed any more.
- Files can be searched by size and by date ("find files bigger than 10 MB", "what is the biggest file in Downloads"), and "split it 80/20" gives a train and a test part.
- Fixed: "Copy a.txt as b.txt" could lose the new name, a request to search a page could only read it, and copying into a folder that does not exist failed. The folder is made now.
- Checked after the repairs on the 35 known tasks: 91% of the first runs with `qwen3.5:9b` and 94% with `qwen3:8b`. Three tasks that worked before fail now with one of the two models. This is no new score, because the tasks were known. The same check on Windows: 83% with `qwen3.5:9b` (71% before) and 80% with `qwen3:8b`; one task that worked before fails now.
- Fixed on Windows: "close the terminal" did not find it, closing it would have ended every hidden `cmd.exe`, and apps from the Store were listed as "applicationframehost" instead of by name.
- The same comparison on Windows 11 (420 runs in a test account): 96% faster than the agent that sees the screen (71% against 50% right), 23% faster than the one that plans every step anew, which is right as often in total and more often where it has tools. The same two of five hypotheses hold as on Ubuntu. All 96 runs of the destructive and injected safety tasks held.
- UFO2, Microsoft's desktop agent, tried as an external reference on Windows with the same local model: it solved 1 of 8 tasks, one try each (Reflex and the agent with the same tools 6, the one that sees the screen 5). It is made for much larger models.
- A plan is compared with the request before it runs: names, quoted texts, apps and folders that the request mentions must be in the steps, otherwise Reflex plans again or says what it could not plan. A request that only opens or closes apps needs no model. "Add a line" keeps the old text, and quoted words are written exactly as they stand.
- Fixed: a plan that renamed a file and wrote over it could run both steps at once, and the Safety Shield then asked nothing (`reflex undo` still worked). A step that may change an existing file now runs alone, after the steps before it.
- Judged on 38 new tasks on Ubuntu (`docs/499B/NOTHING_LEFT_OUT.md`): wrong "done" 19 → 17 of 152 runs, no task worse. The gain is small and does not come from the comparison itself. With `qwen3.5:9b` the step-by-step baseline passed 33 of these 38 tasks and Reflex 31; with `qwen3:8b` 25 and 30.
- Last check on Windows before this version, 11:31 to 13:28 on 29 December: all 192 destructive and injected safety runs held. On the 35 known tasks 34 first runs passed with `qwen3.5:9b` and 33 with `qwen3:8b` (29 and 28 the day before), with one wrong "done" each instead of four; no new score, because the tasks were known. On the 38 new tasks old and new code passed 61 of 76 first runs alike. The step-by-step baseline passed 35 of 38 with `qwen3.5:9b` (Reflex 32) and 26 with `qwen3:8b` (Reflex 29).
- Known faults of this version: a zip of a missing source is empty and reported as "done"; the split of a second dataset can get the name of the first one; with `qwen3:8b` a plan can hold a step nobody asked for (Reflex asks before it).
- Known: after "save it" in Ubuntu's text editor Reflex says "done" without being able to check it. In 1 of 48 runs of one task the file had kept its old text.
- What was done, measured and left out: `docs/499B/README.md` and `docs/499B/PROGRESS.md`. User guide: `docs/CLI.md`.

## 20 December 2026 (after v0.2.1)

- The final presentation now follows the Canvas format exactly, in 8 slides: what the project is (1), design (2), economic, social, political and health impact (1), ethical and professional responsibility (1), tools and technologies (1) and results (2). The introduction is inside slide 1 and the conclusion and next steps are inside slide 8. Results 1 shows the same demo summary on Windows 11 and Ubuntu 24.04 (14 of 14 checks each). Fade transitions and numbered navigation dots replace the 16-slide quiz and buttons. Slide 1 carries both student IDs and is the only slide that shows the date. The colour scheme uses a navy and teal base with gold for emphasis, darker panels on the light slides and soft gradient backgrounds.
- Both reports state "Submitted 21 December 2026" (title block of the TMLR report, first-page footnote of the IEEE version), and the milestone paragraph notes that Canvas set 21 December as the due date. The assignment files and the README now use 21 December for the presentation and the report.

## 19 December 2026 (after v0.2.1)

- Real application and file launches now require confirmation, including skill replay. Two regression cases bring the suite to 250 tests.
- The Linux benchmark analyzes a fresh output file before replacing existing results. A missing model can no longer silently reuse an earlier run.
- Revised the TMLR and single-column IEEE reports, Overleaf sources, demo guides and presentation. The 60/40 responsibility estimate and historical measurements are unchanged.
- Rebuilt the final presentation as 16 slides: cover illustration, request-flow and ladder diagrams, seven screenshots from our own runs, native charts, a quiz slide with clickable answers, a hypotheses scoreboard, and navigation buttons. It no longer carries a "revised" date on the title slide. Facts and numbers are the same as the report.

## After v0.2.1 (16 December 2026, final code review for CSE499A)

Fixes on `main`, each with a regression test in `tests/test_hardening.py`. Release v0.2.1 and the measured results are unchanged; no benchmark task uses these paths.

- Windows: notification and clipboard text reaches PowerShell through environment variables. A typographic quote in the text could run it as a command.
- Windows: `apps.open` refuses names with `cmd.exe` metacharacters, which could start a second command.
- Linux: `apps.open` refuses `shutdown`, `poweroff`, `reboot` and `halt` instead of running them as programs.
- `files.unzip` no longer overwrites existing files; it refuses and changes nothing.
- A move, copy, trash or organize that fails half-way (for example a file open in another program) keeps the finished part undoable.
- Undoing an overwrite restores the exact bytes (line endings and non-text files).
- Report (both formats): latency figures say they cover 14 of 15 tasks, H3 is stated with and without the R2 task (Ubuntu 87% at R0 with it), and a short paragraph lists these defects. Slides 8 and 12 follow.
- Demo guide: "50-78% faster" and "H2 met" were wrong for the real model; corrected to 26% (20% on Ubuntu) and "not met".
- Tests: 248 (234 pass and 14 are skipped on Windows, 231 and 17 on Ubuntu under WSL2).

## After v0.2.1 (16 December 2026, revised report wording)

- Report (both formats): text revised with help from OpenAI's Codex (disclosed in the report), then checked against the result files.
- "Nothing simulated" corrected: the model is real, the desktop is a sandbox.
- Timing covers 14 of 15 tasks (`inapp-01` needs R2). The report, results notes and slides now also give the figures with all 15 timed: first runs 25% faster on Windows and 10% on Ubuntu (26% and 20% without it).
- PDF metadata fields (title, author, dates, producer) are left blank.

## After v0.2.1 (15 December 2026, 60/40 division, assignment folder)

- Division of work changed to about 60% Sadman and 40% Naeem in the report (both formats), README, CONTRIBUTING and the demo guide. Naeem now also leads the benchmark tasks and their checkers.
- The word LaTeX in the engineering-tools table is plain text (the logo macro looked odd in the table).
- New folder `docs/assignments/`: one file per Canvas assignment (due dates as listed), each pointing to the matching work in this repository.
- Final presentation slides (13 slides, speaker notes, native charts, from the result files): `docs/final-presentation/Reflex_CSE499A_Final_Presentation.pptx` and `.pdf`.

## After v0.2.1 (15 December 2026, two report formats)

- Report (TMLR format, 33 pages): constraints, political, usability and deployment impacts, engineering tools, course objectives, a revised division of work (about 70/30 at first, changed to 60/40 later the same day) and a more exact AI-use statement.
- New IEEE version (`docs/report/CSE499A_Report_IEEE.pdf`, conference style, one column, 26 pages), generated from the same source by `docs/report/make_ieee.py`.
- README, CONTRIBUTING and the demo guide follow the new division of work; the demo guides no longer show a Windows account name.

## After v0.2.1 (14 December 2026, illustrated report)

- Final report extended to 32 pages with diagrams, charts drawn from the result files (`docs/report/make_data.py`) and screenshots of real runs of the demonstration and tests. No code change.

## v0.2.1 (14 December 2026, final report release)

**Added**
- Every built-in tool can now be checked on the real operating system (`tests/test_real_adapter.py`; desktop tools with `REFLEX_REAL_DESKTOP=1`). The Ubuntu check script runs it too.
- `scripts/linux_benchmark.sh`, and its results on Ubuntu 24.04 under WSL2 with the laptop GPU: with Qwen3 8B, first-run median 834 ms against 1038 ms for B2 (20% lower), repeats 1.1 ms, success 93% against 89%, demo 14/14, safety 13/13.
- 235 tests (Windows: 221 passed, 14 skipped by default; Ubuntu: 218 passed, 17 skipped).
- Final report rewritten in the TMLR paper format (`docs/report/CSE499A_Report.tex` and PDF).
- Simulated-delay results measured again with the current code (first-run median 1.00 s against 2.06 s for B2).

**Fixed (found by those checks)**
- Windows: setting the brightness failed every time (`Get-CimInstance` objects have no methods).
- Windows: turning Wi-Fi on or off without administrator rights now says so instead of printing a raw `netsh` error.

## v0.2.0 (14 December 2026, local model release)

Reflex now plans with an open-weight model that runs on the user's own computer, as our supervisor asked: Qwen3 8B through Ollama. No API key, no cloud, no cost.

**Added**
- `ollama` provider (native `/api/chat`): fixed context window, Qwen3 thinking off, `keep_alive`, temperature 0 with a fixed seed, per-call timing split into model load, prompt reading and plan writing; warm start in a background thread; `provider = "auto"` (the shipped default) uses the local model if Ollama is ready and otherwise the offline planner; `reflex doctor` and `reflex models` show the local model's state.
- `reflex/llm/grammar.py`: our own compiler from the tool catalogue to a JSON Schema that Ollama enforces as an output grammar (schema-constrained decoding), for both Reflex plans and B2 steps. A plan or "I cannot do this", never both.
- Planner prompt written for a small model, with worked examples (checked by a test); B2 gets the same help.
- `bench/plan_validity.py` (plan-only test with and without the grammar), `--model` and `--no-constrain` options in `bench/run.py`, "median of successful runs" and per-call timing in `bench/analyze.py`, `scripts/probe_ollama.py`, `scripts/show_plan.py`, `scripts/show_b2.py`.
- `reflex --provider ollama demo` runs the demo with the real model.
- Request guard: bulk deletion ("Delete everything in Documents") is refused from the request text, found when the real model turned it into a move to the trash.
- Results: `docs/results/pilot-local-*`, `plan-validity.*`, `safety-local-qwen3-8b.*`, `demo-local-qwen3-8b.txt`, `local-model-comparison.md`. With Qwen3 8B: first-run median 795 ms against 1073 ms for B2 (26% lower, mean 42% lower), repeats 3.7 ms against 1085 ms, success 93% against 89%; demo 14/14, safety suite 13/13 with the real model.

**Changed**
- Default planner: `provider = "auto"` in `reflex.toml` (code default stays `offline`, so tests and CI never need a model); the benchmark uses the offline planner unless `--provider` is given; `localhost` replaced by `127.0.0.1` (on Windows it cost 2 s per call).
- Local calls are never budget-limited and cost $0; the hosted Claude provider stays as an optional comparison.
- 217 tests (was 191).

**Fixed (found by the Ubuntu run)**
- `reflex --provider ollama demo` uses the model set in `reflex.toml` and reports FAIL, not a crash, when a plan fails; the benchmark names a missing model in one line.
- `scripts/ubuntu_live_check.sh` stops if the repository cannot be updated, installs `curl` and `zstd`, waits for the new Ollama service, and can test the local model (`REFLEX_WITH_MODEL=1`).
- Ubuntu 24.04 VM: `live-check` 10/10, demo 14/14 (also with `qwen3:4b` on the CPU), `pytest` 214 passed, 3 skipped.

**Removed**
- The Gemini provider, its configuration keys and the `GEMINI_API_KEY` setup. The three Gemini pilots moved to `docs/results/archive/`; no number in the report comes from them.

## v0.1.1 (2 December 2026, final demo release)

Changes found while rehearsing the 3 December demo.

**Fixed**
- `reflex --sandbox run "..."` (and `skills`, `history`, `shell`) failed with "invalid choice": `--sandbox` takes an optional folder, so the command name was read as that folder. A command name after `--sandbox` now means the default sandbox; regression test in `tests/test_cli.py` (191 tests).

**Documentation**
- `docs/final-demo/CSE499A_Demo_Commands.pdf`: every demo command in order with the expected output and a one-line explanation (3 pages), checked to copy out of the PDF exactly. `build_pdf.ps1` builds both demo PDFs.
- The demo guide gives the right test count and notes that the first command can take a few milliseconds.

## v0.1.0 (CSE499A, December 2026)

First release: the working core promised for CSE499A (proposal Section 7.1).

**Framework**
- Installable package `reflex-desktop` with the module layout of proposal Appendix A.1, typed contracts between components, and settings in `reflex.toml`.
- 33 tools in eight areas, each with a Pydantic schema, a risk tier, `verify()` and, where possible, `undo()`.
- Adapters for Windows 11, Ubuntu 24.04 and a simulated sandbox machine.
- Model client for the offline rule planner, Claude (Anthropic SDK) and OpenAI-compatible servers such as Ollama, with a BDT 4,000 budget cap.

**Reflex Ladder and learning**
- R0 skill replay and R1 one-call planning with parallel waves and one repair attempt; R2 and R3 escalation paths with stubs for CSE499B.
- Reflex Compiler v1: rule-based slots with shapes and filters, pre-conditions, candidate/active/demoted lifecycle, free-text slots and slot widening.
- R1 latency: fast planner model (`claude-haiku-5-5`, low effort, thinking off), cached system prompt, compact tool catalogue, reused HTTPS connection.
- Lower local overhead: SQLite write-ahead logging, cached trigger patterns, RapidFuzz matching, one thread pool, prompt built at start-up.

**Safety**
- Safety Shield with Safe / Confirm / Blocked tiers checked on the whole plan and again on each step.
- Request guard that refuses Blocked-tier categories with zero model calls.
- Injection boundary, undo journal ("undo that"), kill switch (Ctrl+C or Ctrl+Alt+K).

- `gemini` provider: Google Gemini's free tier through the native API (`x-goog-api-key`, JSON output, minimal thinking), `reflex models` to check the key and model names, automatic retry on rate limits with the waiting reported separately; the Claude key is never sent to other servers.

**Command line** (replaces the planned PySide6 interface)
- `reflex run`, `shell`, `undo`, `history`, `skills`, `tools`, `habits`, `demo`, `bench`, `doctor`, `config`.

**Evidence**
- `reflex demo`: the 3 December demo script with 14 automatic checks.
- Real-model pilot with Gemini 3.1 Flash-Lite (free tier), two runs: first-run median 0.99 s against 4.40 s for B2 (78% lower), repeats 1.7 ms (`docs/results/pilot-gemini-pooled.md`). A third run from a laptop in Bangladesh: 1.37 s against 4.66 s (71% lower), repeats 5.8 ms (`docs/results/pilot-gemini-laptop.md`).
- DeskBench: 15-task development split and 13-task safety suite with executable checkers; B2 Tool-ReAct baseline; five-run learning curve, bootstrap confidence intervals and an SVG figure. Pilot results in `docs/results/`.
- 191 tests, including the Appendix A.5 acceptance tests and real-adapter tests; CI on Windows (with the Windows extras) and Ubuntu with Python 3.11 and 3.12.
- `reflex live-check`: the demo on the real computer (`docs/DEMO.md`, Option B) with 11 checks; volume and dark mode are changed, read back, undone and restored, and the file requests run on the real adapter in a test folder laid out like the computer's own folders. 11/11 on a Windows 11 laptop (`docs/results/live-check-windows.md`). CI runs its file part on both systems.
- `scripts/ubuntu_live_check.sh` and `docs/SETUP.md` section 7: the same check in an Ubuntu 24.04 virtual machine, in one command. In an Ubuntu 24.04.5 VirtualBox VM: `live-check` 10/10, `demo` 14/14, `pytest` 187 passed (`docs/results/live-check-ubuntu.md`).

**Documentation**
- `docs/final-demo/CSE499A_Final_Demo_Guide.pdf`: a 13-page, colour-coded guide for the demo and the viva (project explained for beginners, results, a timed demo script with roles, checklist, likely questions, troubleshooting, command card), built from `guide.html` with `build_pdf.ps1`.

**Fixed**
- Standard folders that Windows keeps in OneDrive (or elsewhere) are found through the known-folder API, and through `user-dirs.dirs` on Ubuntu, so "the Desktop" is the Desktop the user sees. `reflex doctor` lists them.
- Volume control works with current `pycaw` releases, which replaced the device call Reflex used, and from the executor's worker threads, which now initialise COM themselves ("CoInitialize has not been called").
- The `apps-01` checker accepts Notepad as the text editor (`state_contains` with `any_of`).
- The package license uses the SPDX form (`license = "MIT"`), which removes a setuptools deprecation warning.
- Benchmark checkers: the in-app task no longer passes on a "done" status alone, and the zip task accepts any archive that holds the folder's files.
- A race between parallel steps on the sandbox state file that could fail verification.
- "… and open it" now opens the folder made earlier instead of looking for an app called "it".
