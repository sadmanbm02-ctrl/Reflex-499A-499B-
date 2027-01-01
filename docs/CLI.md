# How to use Reflex: typed, spoken or in the window

One agent, three ways in. They share the skills, the safety rules, the history and the undo, so a request learned in one is known in the others.

| You want to | Use | Section |
|---|---|---|
| type one request, or call Reflex from a script | `reflex "Mute the sound"` | [`reflex run`](#reflex-run-request--y---json) |
| type several | `reflex shell`, or a list from a pipe: `reflex run -` | [`reflex shell`](#reflex-shell--y) |
| speak | `reflex listen`, or hold `Ctrl+Alt+R` while the window is open | [`reflex listen`](#reflex-listen--y---text---setup---check---wav-file) |
| see every step, approve with a button | `reflex gui` | [The window](#the-window) |

# Command-line reference

Run `reflex --help` or `reflex <command> --help` for the built-in help. `python -m reflex` is the same as `reflex`.

## Global options (before the command)

| Option | Meaning |
|---|---|
| `--sandbox [DIR]` | Use a simulated machine. Its `DIR/home` is "~", settings are simulated, and the database lives in `DIR/.reflex`. Without DIR: `~/.reflex/sandbox` |
| `--provider auto\|ollama\|offline\|openai_compat\|anthropic` | Override the planner provider from `reflex.toml` (`ollama` = the local Qwen model) |
| `--config FILE` | Use a specific `reflex.toml` |
| `--data-dir DIR` | Where the database lives (default `~/.reflex`) |
| `--no-color` | Plain output |
| `-v, --verbose` | Show ladder decisions and file lists |

## Commands

### `reflex run REQUEST [-y] [--json]`

Runs one request. A request in quotes needs no `run`:

```bash
reflex "Set the volume to 30% and turn on dark mode"
```

A single unknown word is never sent to the model: `reflex histroy` stops with "did you mean 'history'?".

`reflex run -` reads requests from a pipe, one per line, and stops at the first that does not succeed. A line of the list never answers a question, so a step that needs approval stops the list unless you add `-y`.

```powershell
Get-Content requests.txt | reflex run -
```

```bash
reflex run - < requests.txt
```

Real desktop launches through `apps.open` or `files.open` require approval, including during skill replay. The sandbox simulates these launches. Confirm-tier steps ask `Proceed? [y/N]`. With `-y` they are approved automatically; Blocked steps are still refused. A saved skill that changes something is replayed only for the same words, in any order; a new wording asks the model once, which takes about a second.

With the local model, a plan that changes something gets a second, short question to the same model: does it do what was asked? If the answer is not a clear yes, Reflex shows the steps and asks `Proceed? [y/N]`. `-y` does not answer this one, a run without a terminal stops, and such a plan is never learned as a skill. The local model also likes to add a notification, a file write, a clipboard copy or an "open" step: if your request has no word for one, nothing else needs it and another step remains, Reflex leaves it out, says so and does not learn a skill from that run. It can be wrong about unusual wording; say "notify", "write", "copy to the clipboard" or "open" and the step stays. The check can be wrong both ways (numbers in `docs/499B/results/plan-*.md`). `--json` prints the full `EpisodeResult` and nothing else; questions, warnings and progress go to the error stream. With `run -` you get one object per line.

```bash
reflex --sandbox run "Move all PDF files from Downloads to the Desktop"
```

```bash
reflex run --json "What is using my RAM?"
```

Exit codes: `0` done, `1` failed, `2` blocked, declined, asked back or typed wrong.

`undo`, `history`, `rules`, `watch`, `skills`, `tools`, `habits`, `doctor`, `config`, `models` and `listen` take `--json` too.

Requests in a Blocked category ("Format the C drive", "Turn off the firewall", ...) are refused before planning, with zero model calls.

#### While the window is open

An open `reflex gui` is ready to work, so `reflex "..."` and `reflex run ...` hand their request to it. That saves the start of the program, 0.2 to 0.4 s. Nothing else changes: the output, the questions, `--json` and the exit code come to your terminal, Ctrl+C stops the request after the step that is running (or at once while the model is still planning), and closing the terminal stops it too. The window shows the run as "from a terminal".

The program starts as usual when something does not fit:

* the window is busy or was opened with `--sandbox`, `--config`, `--data-dir` or `--provider`;
* your command has such an option, a `REFLEX_...` variable is set, or another `reflex.toml` applies in the current folder;
* one of the two runs as administrator (root);
* it is another command, such as `reflex undo`, `reflex shell` or `reflex run -`.

A request never runs twice: once it has been sent there is no second start, and if the window is closed in the middle the terminal says so. The two talk through a named pipe (Windows) or a socket file (Ubuntu), not through the network, and each proves with a random word that it can read your `~/.reflex` folder.

### `reflex shell [-y]`

Interactive prompt (the command bar). Type requests. Commands: `:help`, `:undo`, `:history`, `:skills`, `:tools`, `:quit`. Ctrl+C during a task triggers the kill switch.

An empty line listens: press Enter, speak, stop. It needs the speech model of `reflex listen`.

### `reflex listen [-y] [--text] [--setup] [--check] [--wav FILE]`

Say one request and stop talking; Reflex writes down what it heard and runs it. Enter ends the listening at once.

* **Set it up once:** `pip install -e ".[voice]"`, then `reflex listen --setup`. It downloads the speech model Parakeet TDT 0.6B v3 (488 MB, from github.com/k2-fsa/sherpa-onnx, licence CC BY 4.0) after you say yes. On Ubuntu also `sudo apt install libportaudio2`.
* **Private.** The sound is turned into text on your computer and is never saved. The microphone is open only while Reflex says "Listening". There is no wake word.
* **A voice cannot approve.** Steps that need a yes still wait for a key or a click.
* **Spelling.** Numbers become digits ("thirty percent" is 30%), and folders and apps on this computer keep their own spelling (CSE499, Visual Studio Code).
* `--text` only prints what was heard, `--wav FILE` takes a 16 kHz mono recording in place of the microphone.
* `--check` shows 20 sentences to read aloud and counts how many arrive exactly. Do this first: it is the only way to know how well it hears *you* in *your* room.

How well it hears, on recordings that are not ours: on 300 spoken assistant commands from the public SLURP set, 9.4% of the words were wrong and 63% of the sentences arrived exactly; on ten Bengali speakers of the Speech Accent Archive reading a text, 3.0% of the words were wrong. Turning a sentence into text takes about 0.07 s. Requests have to be in English.

A terminal cannot tell when a key is let go, so `reflex listen` waits for a short silence. Holding a key is faster: see the window.

### `reflex undo`

Reverses the last task as one unit. Typing "undo that" in `run` or `shell` does the same.

### `reflex history [-n N]`

The last N requests, with ok/fail, rung, total milliseconds and model calls.

### `reflex rules [pause N | resume N | remove N]`

The [rules](#rules-what-reflex-does-by-itself) with their number, state and the files they have handled. `all` instead of a number means every rule.

### `reflex watch [--json]`

Keeps the rules running in this terminal until Ctrl+C. Not needed while the window is open.

### `reflex skills [list | show NAME | name OLD NEW | pin NAME | forget NAME]`

* `list`: every skill with state (builtin / candidate / active / demoted), runs, median time and trigger.
* `show`: the full skill (triggers, slots, templated steps, pre-conditions).
* `name`: give a skill a name, e.g. `reflex skills name make_dir_find_move "lab mode"`. For skills without slots the name also becomes a trigger.
* `pin`: trust a candidate now (make it active).
* `forget`: delete a learned skill.

### `reflex tools [--area AREA]`

The catalogue: tool name, risk tier, whether it can be undone, and a description.

### `reflex habits`

Requests (or pairs of consecutive requests) you repeated three or more times. Suggestions only; nothing is automated.

### `reflex forge "REQUEST" | --list | --forget NAME` (CSE499B)

Tool Forge: when no tool can do a request, a local model writes one. You need a terminal, because you are asked twice and there is no `--yes`.

1. Reflex shows the code and the exact change, for example `timeout monitor-timeout-ac: 0 -> 7 minutes`. Check that this is the setting you meant.
2. **Try it now?** The change is made, read back and put back.
3. **Keep this tool?** It joins the tool list as `forged.NAME` and asks before each use until it has worked three times.

A forged tool can only run the commands in `reflex/safety/commands.py`: on Windows, power settings and a few read-only listings; on Ubuntu, a list of GNOME settings, the power profile and a few read-only listings. It has no file access, and it may only change the settings you saw in step 1. To take back a wrong result, run `reflex undo` first and then `reflex forge --forget NAME`.

Limits: the window (`reflex gui`) can use added tools but not create them, and a kept tool changes the same setting every time (ask for a second tool for another one). The planner can also add steps of its own around an added tool, such as a notification or writing a new file. These are not asked about separately: when Reflex does ask about a step it lists under the question what else the plan will do if you approve (none of it has run yet, and none runs if you say no), so read that line before answering. `reflex undo` reverses a file write ([forge suite](499B/results/forge-suite.md)).

### `reflex demo [--dir DIR] [--keep]`

The self-checking demo in a fresh sandbox, with the offline planner so that it is the same on every machine. Exits `1` if any check fails. `reflex --provider ollama demo` runs the same script with the local Qwen model planning the R1 steps.

### `reflex live-check [--yes] [--no-settings] [--report FILE.md]`

The demo on the real computer (`docs/DEMO.md`, Option B), with 11 PASS/FAIL checks. It asks first (unless `--yes`), changes the volume and flips dark mode through Reflex, reads them back, undoes them, repeats at R0, and finally sets both back to their starting values even if a step failed. The file requests (CSE499 move, undo, Lab5 at R0, blocked deletion, planted instruction) run through the real adapter in a temporary test folder laid out like this computer's own folders, so your files are never touched. It uses a temporary database. `--no-settings` skips the settings part (CI runs it this way), and `--report` writes a markdown record such as `docs/results/live-check-windows.md`. Exits `1` if any check fails and `2` if you decline.

### `reflex bench [--suite dev|safety] [--repeats N] [--call-ms MS] [--conditions reflex,b2]`

Runs `bench/run.py` (needs a clone of the repository). Same as `python -m bench.run`. `--repeats 4` gives five runs per task (the learning curve), `--call-ms 1000` makes each offline model call wait 1 s, and `--conditions` picks Reflex, the B2 Tool-ReAct baseline or both. The global `--provider` option also applies. See `docs/results/README.md`.

### `reflex doctor`

Shows the OS, adapter, home folder, database, planner, whether the local model and the speech model are ready, what this machine can do, and which optional packages are installed.

### `reflex models`

Lists the models Ollama has downloaded on this computer and marks the configured one. If the configured model is missing it tells you the `ollama pull` command.

### `reflex config`

Prints the active configuration as JSON.

## The window

`reflex gui` opens it (`pip install -e ".[gui]"`; global options go before it, so `reflex --sandbox gui` is the safe way to try). Type a request and press Enter, or hold a key and speak.

| Key | What it does |
|---|---|
| Enter | Run the request |
| `Ctrl+Space`, held | Speak; it runs when you let go. A short press listens until you stop talking |
| `Ctrl+Alt+R`, held, in any program | The same, without leaving that program. A small strip shows what was heard; the program in front keeps the keyboard, so "make the second line bold" means that one |
| `Ctrl+Enter` | Approve the step shown. The button does not react in the first 0.4 s, so a key meant for something else cannot approve |
| Esc | Stop, and "no" to an open question |
| Up, Down | Earlier requests |

**The line** in the middle is the run as it happens: to the right is time in milliseconds, up is the rung of the ladder (R0 to R3). A learned request is a short flat line; the grey line behind it is how long the same request took the first time. When a step waits for your approval the line stops at an open switch, and undo runs it backwards.

* The small strip and `Ctrl+Alt+R` work on Windows. Change the key with `talk_hotkey` in `reflex.toml`.
* **Ubuntu:** Wayland gives programs no global keys. Add one yourself: Settings > Keyboard > View and Customise Shortcuts > Custom Shortcuts, command `gnome-terminal -- /full/path/to/.venv/bin/reflex listen` (we have not tried this on a real desktop yet). In the window `Ctrl+Space` works as on Windows. On Ubuntu the window has been tested with its automatic tests, not yet by hand on a desktop.
* Without PySide6, or with `reflex gui --classic`, you get the plain window of CSE499B (Ubuntu: `sudo apt install python3-tk`).

Web, data and model requests need `pip install -e ".[ml]"`, for example `reflex --sandbox run "Fetch the wine dataset, split it 80/10/10 and train a random forest on it"`.

## Everyday requests need no model

About 40 everyday things run without the AI model, also the first time, and the same way by typing, by voice and in the window. You can say them in many ways:

| You want | For example |
|---|---|
| Sound and screen | "turn the sound off", "make it louder", "dim the screen", "volume at 35 percent", "dark mode" |
| Settings of the computer | "turn off the wifi", "battery saver on", "lock my laptop", "take a screenshot" |
| An answer | "what time is it", "how much battery is left", "what is eating my memory", "what's my ip" |
| Apps, sites and folders | "open notepad", "close the calculator", "go to youtube", "open my downloads" |
| A reminder | "remind me in 10 minutes to check the oven", "wake me at 6:30 am" |
| Move or copy files of one kind | "move all PDFs from Downloads to Documents/PDFs", "copy all photos and videos from my Desktop into a folder called Trip" |
| Work with files | [PDFs and photos](#pdfs-and-photos), for example "turn my last 3 photos into a pdf" |
| Something that happens by itself | [Rules](#rules-what-reflex-does-by-itself), for example "whenever a PDF lands in Downloads, move it to Documents/PDFs" |

Up to eight of them fit in one sentence: "mute the sound, dim the screen and open notepad". What does not get in each other's way is done at the same time, and one `reflex undo` takes all of it back. If Reflex does not know one of the parts, the whole sentence goes to the model.

A new folder without a place ("a folder called Trip") goes beside the files. If there is nothing to move, Reflex says so at once. A single file, "all receipts", "the big PDFs" and a folder that it cannot find go to the model.

Polite words change nothing: "hey reflex, could you please ..." is the same request, also for what Reflex has learned.

Reflex does not guess. The whole sentence has to fit, and an app has to be installed under that name. "Mute Chrome", "turn off the wifi in 10 minutes" and "open my journal" go to the model as before. Shutting down, restarting, sleeping, closing an app and switching the Wi-Fi still ask first.

Opening an app asks nothing if "open Photos" is all you said, and neither does opening one of your own folders. Everything else that starts a program still asks: an app that the model chose, a file, a terminal, and Start menu entries that do something at once, such as "uninstall ..." or "... reset preferences".

Time from the end of the request to the finished step (practice mode, 2 January 2027, `qwen3.5:9b` already loaded, middle value of six everyday requests and of five that need the model):

| | Voice | Window | Command line |
|---|---|---|---|
| Everyday request, first time | 70 ms | 7 ms | 430 ms |
| Request that the model has to plan | 920 ms | 740 ms | 1,220 ms |
| Any request that Reflex has learned | 70 ms | 7 ms | 430 ms |

The command line counts the start and the end of the program, which is nearly all of its 430 ms. We also ran the 5,005 different sentences of the public SLURP collection (test and development part) through it, which other people wrote for a voice assistant: 51 were taken, the rest go to the model. We read all 51. In 47 Reflex does what the speaker wanted; four were meant for a device at home ("power off" twice, "go to sleep", "open my music"), and Reflex takes them as meant for the computer. Power off and sleep ask first. The score of the project was not measured again with this change.

## PDFs and photos

Small jobs for which many people upload private files to a website. Reflex does them on your own computer:

| You want | For example |
|---|---|
| One PDF out of several | "merge a.pdf and b.pdf into all.pdf", "merge every pdf in Downloads" |
| Photos as a PDF | "turn my last 3 photos into a pdf", "put the photos in my Assignment folder into one PDF under 5 MB" |
| Some pages of a PDF | "take pages 2-5 and 8 out of book.pdf", "remove page three from cv.pdf", "split book.pdf" |
| Pages as pictures | "convert slides.pdf to png" |
| A photo of a given size | "make me.jpg 300x300 under 100 KB", "crop me.jpg to a square", "resize my signature.png to 300x80 under 60 KB" |
| Another kind of picture | "convert logo.webp to jpg" |
| Photos that do not say where they were taken | "remove the location from the photos in Trip" |
| A smaller PDF | "compress report.pdf to 2 MB" |

It needs two small packages: `pip install -e ".[papers]"`. These sentences need no model, and "... and open it" shows the result at once. Said in another way ("I need me.jpg as a 413x531 picture below 50 KB for my visa form"), the local model finds the same step.

**Your files stay as they are.** The result lies beside the original under a name that tells what it is; several results get a folder of their own, such as "under 50 KB". `reflex undo` takes them away again. "... and delete the original" asks first and moves the original to the trash.

- A photo is cut to the new shape, never stretched, and Reflex says so. A signature is not cut, it gets a border.
- A limit such as "under 100 KB" is kept, or Reflex says how small it can get. The number of pixels that you asked for does not change. A PNG with a limit becomes a JPG, which is smaller.
- A PDF gets smaller by packing its pictures. Text stays text, and the pages are compared before and after. A PDF that is mostly text is refused with the reason.
- Photos lose their location when they go into a PDF. Filled in forms stay readable after joining.

Not possible: HEIC photos, PDFs with a password, turning pages, telling how many pages a PDF has. "Compress report.pdf" without a size makes a zip.

Measured in practice mode, without the 0.4 s that the command line needs to start:

| | Time |
|---|---|
| Join small PDFs, take pages out | 10 to 20 ms |
| Photo to 300x300 under 100 KB | 50 ms |
| Location out of the photos of a folder | 0.10 s |
| 8 photos into one PDF | 0.44 s |
| PDF of 8 pages from 3.3 MB to under 1 MB | 1.2 s |
| Free wording, planned by `qwen3.5:9b` | 0.8 to 1.6 s |

The last row comes from 12 sentences that we had also used to improve Reflex, so it is no score. All 12 worked. Of 12 harder ones, some of them impossible on purpose, 10 were done right or honestly refused.

## Rules: what Reflex does by itself

Say once what should happen and when. Reflex shows the rule, asks once, and from then on does it alone.

| When | For example |
|---|---|
| A new file comes | "whenever a PDF lands in Downloads, move it to Documents/PDFs" |
| | "when a new photo lands in Downloads, copy it to Pictures/Backup and tell me" |
| | "whenever a receipt lands in Downloads, add it to my receipts table" |
| At a time | "every weekday at 9 am open Notepad and my downloads folder", "remind me every hour to stretch" |
| The battery or the charger | "when the battery is below 20%, turn on battery saver", "when I plug in the charger, set the brightness to 90%" |

Rules work while the window is open, or while `reflex watch` runs in a terminal. Files that came in between are handled at the next start. A time that was missed is made up for within one hour, once.

| You want | Type | Or say |
|---|---|---|
| See all rules | `reflex rules` | "show my rules" |
| Stop one for a while | `reflex rules pause 1`, `reflex rules resume 1` | "pause rule 1", "resume rule 1" |
| Remove one | `reflex rules remove 1` (or `all`) | "delete rule 1" |
| Take back what a rule did last | `reflex "undo rule 1"` | "undo rule 1" |

`reflex undo` alone never touches the work of a rule, so it always means the last thing that you asked for.

**What a rule may do.** With files: move, copy, add to a table, and tell you. At a time or for the battery: everyday requests that ask nothing, and "tell me ...". A rule that would need a question each time (switch off the Wi-Fi, close an app, shut down) or the AI model (zip a folder) is refused when you set it up.

**What keeps it safe.**

- A file counts as complete when it has not changed for half a second. Half downloaded files are left alone.
- What a rule puts somewhere starts no other rule, so two rules can not chase a file in a circle.
- More than 100 files within 10 minutes pause the rule, and Reflex says so.
- "Every day at 5" asks back: in the morning or in the afternoon? The shortest interval is 5 minutes.
- A battery rule runs once when the level is reached. It counts again after the charger was plugged in or the battery has risen by 3%.
- Two windows that are open at the same time run a rule once.

**Receipts** need a local model that sees pictures, such as `qwen3.5:9b`. Reflex reads four papers at a time and writes into `Documents/receipts.xlsx`, or into the table that you name. A paper that can not be read is tried again after 10 minutes, three times at most.

Measured in practice mode, from the moment the file lands: 0.66 to 0.77 s until it is moved, half a second of it is the wait above. A photographed receipt is in the table after 6.5 to 8.3 s (`qwen3.5:9b`), nearly all of it is the model looking at the photo, two or more times. Limits: a file that is replaced by another one of the same name within a quarter of a second is not seen as new, and "move it and add it to my table" has to be one rule, not two.

## When something does not work (PC Doctor)

Say what is wrong, in your own words:

```powershell
reflex "my internet isn't working"
reflex "there is no sound"
reflex "why is my pc so slow?"
```

Reflex looks for the cause, names it, offers one repair, and does it only after your yes. Then it looks again. `reflex undo` puts every setting back. The usual sentences need no model and no internet.

* **Internet:** Wi-Fi off, not connected, a proxy that does not answer, website names that are not found, a network that wants a sign-in, no answer from outside. It does not measure the speed.
* **Sound:** no speaker, muted, volume near zero. Reflex cannot hear, so it says what it changed and which speaker is in use, and never "fixed".
* **Slow:** power saving while plugged in, one program that keeps the processor busy, full memory, full disk.

`-y` does not answer for you when a program would be closed, or when you asked a question ("why is ...?"). It makes at most three repairs for one request, and closes at most one program. The exit code is 0 when all is well or repaired, 1 when a cause is left that you have to remove, and 2 after a no. It works on Windows, on Ubuntu and in practice mode. The whole table and its test are in [PC_DOCTOR.md](PC_DOCTOR.md).

## Receipts and other papers into a table

Name the folder with the photos, scans or PDFs, and say what you want from each paper:

```powershell
reflex "make an excel table of the receipts in my downloads with shop, date and total"
```

You get one row per paper: a link to the file, your columns, and a last column that says what was checked. A model on this computer reads the papers, and nothing is sent anywhere. The sums are done by code, never by the model. It needs `pip install -e ".[papers]"` and a model that reads pictures (`ollama pull qwen3.5:9b`); PDFs with text need no picture model.

| The last column begins with | Meaning |
|---|---|
| `checked:` | Other amounts on the same paper lead to this total, for example the items plus the tax. What was compared is named. For a PDF with text, every value also has to be in that text. |
| `not checked:` | Nothing on the paper to compare with. |
| `look at this:` | The sum is off, a value is missing, a paper is there twice, or the file could not be read. The row is coloured and says why. |

* **"hard to read: 19.98"** means that the model was not sure of a digit. A large photo or a scan then gets a second, closer look: Reflex finds the paper in the photo and reads only that part.
* **Names are never checked**, because nothing on a paper proves them. Dates are checked only for being a date. When 03/04/2024 could be March or April, the other papers decide, and the last column says how it was read.
* **Use the original photo.** In a very small copy a digit can be wrong without a warning.
* JPG, PNG, WebP, BMP, TIFF and PDF work (the first three pages of a PDF); HEIC photos have to be saved as JPG first. The table can be `.xlsx` or `.csv`. An existing table is never overwritten, and `reflex undo` takes the new one away.

**How well it reads.** Measured once (commit `5cd312e`) on 473 papers that were not used while building it: receipts from the public sets [CORD](https://huggingface.co/datasets/naver-clova-ix/cord-v2) and [SROIE](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE), and [invoices](https://huggingface.co/datasets/katanaml-org/invoices-donut-data-v1). The model may have seen public sets like these when it was made.

| | |
|---|---|
| Right totals | 447 of the 468 that have a published answer (95.5%) |
| Right when the row says `checked:` | 409 of 418 (97.8%) |
| Rows to look at | 52 of 473 (11%); most of them were right |
| Wrong total without a warning | 10: in two the published answer is not what the paper says, four are one cent off (rounding), four were really misread, each by a factor of a thousand or more |
| Dates, names of shops or sellers | 366 and 344 of 373 |
| Time | 1.3 to 2.0 s per paper, on a laptop with an RTX 5070 Ti |

Readings like the four worst ones get a warning since then (`26.250: thousands or cents?`, `5.900.000: too many digits`). The numbers above are from before that.

## Questions about the computer (CSE499B)

| Ask about | For example | What the answer shows |
|---|---|---|
| A setting | "is dark mode on?", "is the Wi-Fi on?", "is Bluetooth on?", "how bright is my display?", "what power mode am I in?" | The setting by name and its value, such as `dark mode is off` |
| Sound | "how loud is my volume?", "is my sound muted?" | `volume is 40%, not muted` |
| Apps | "which apps are open?", "is Chrome running?" | The apps with an open window, or whether that one is running |
| Files | "what is in my Downloads folder?", "how many PDFs are in Documents?", "what is in notes.txt?" | How many files, with the first 15 listed, or the text of the file |
| The computer | "what is using the most memory?", "which program is using the most CPU?", "how much RAM is free?", "is my laptop charging?" | The numbers. All processes of one program are added up |

* A plain question can only read. It gets one step, and that step cannot change anything on the computer. One kind of question goes further: "why is there no sound?" finds the cause and then asks whether to repair it (see above). An added tool from `reflex forge` can answer too, and is asked about first.
* When no tool can read something, Reflex says so. It does not always notice: "are there any Windows updates waiting?" and "is night light on?" read another setting. The answer names what was read, so check that it is what you asked about.
* The question about CPU takes about a second, because the load is measured for half a second.
* On Ubuntu the list of open apps needs the R2 packages below. Without them you get the names of the running programs.

## Finding files and splitting datasets (CSE499B)

| Ask for | For example |
|---|---|
| Files by size | "find files bigger than 10 MB in Downloads" |
| The biggest, smallest, newest or oldest | "what is the biggest file in Downloads?", "find the 3 newest PDFs in Documents" |
| A split | "split the iris dataset 80/20", "split it into 80% train, 10% validation and 10% test" |

* "Newest" means changed last. That need not be the file you downloaded last.
* Without shares the split is usually 70/15/15, but the model sometimes picks 60/20/20, so name them if they matter. A pair like 80/20 means train and test; name validation if you want that part.
* Before files are moved or put in the trash by size or age, Reflex asks which ones, unless the plan matches your words exactly. "Between 1 MB and 5 MB" is always asked. "Older than 30 days" is not supported.
* "Delete the biggest file" is often blocked, because the model plans to delete it for good. Say "move it to the trash".

## Limits of one request (CSE499B)

* A plan has at most 12 steps. Split a longer job into two requests.
* A long text written by the model, such as a summary, can take minutes. Reflex waits as long as the text keeps coming; Stop, Esc or Ctrl+C ends it.

## Windows, power, timers and screenshots (CSE499B)

| Ask for | For example | Works on |
|---|---|---|
| Arranging a window | "minimize Chrome", "put Word on the left half of the screen", "minimize all windows" | Windows |
| Listing open windows | "what windows are open?" | Windows; Ubuntu with the R2 packages below |
| A timer or reminder within a day | "remind me in 20 minutes to drink water", "remind me at 17:30 to submit the lab" | both |
| A screenshot, saved in Pictures | "take a screenshot" | Windows; Ubuntu on X11 only (needs `pip install -e ".[vision]"`) |
| Bluetooth on or off (not pairing) | "turn off Bluetooth" | both |
| Power mode | "switch to power saver mode" | both |
| Sleep, restart, shut down | "zip the Documents folder and then shut down the PC" | both |

* Sleep, restart and shut down are always asked about, and `-y` does not approve them. They run after every other step, and not at all if one of those fails.
* Shutting down or restarting starts 30 seconds after your yes. `reflex undo` stops it in that time. Apps are not forced to close, so an app with unsaved work can hold it up and ask you.
* Only a reminder can happen later. Settings, apps, the screen and power asked for at another time are refused: "turn off the Wi-Fi at 22:00", "open Spotify at 7 pm", "mute for an hour", "lock the screen when the movie ends". "Shut down when it's done" works after a copy, zip, download or training step in the same request, because Reflex sees those end.
* Moving files, downloading, and opening files or pages are not covered by that check, so "move the photos at 8 pm" may move them now.
* The check uses lists of English words. It wrongly refuses some sentences: for "lock the screen after closing Chrome" say "close Chrome, then lock the screen". Other sentences can get past it, so read the question before you answer yes.
* Sleep, restart and shut down are refused unless the request clearly means the whole computer, so "restart Chrome" is refused. Say "close Chrome and open it again".
* A timer works once and within the next 24 hours, so Reflex refuses "remind me on Friday". Give a time such as "in 20 minutes", "in 1 hour and 30 minutes", "at 7 a.m.", "at 17:30" or "at noon"; "tonight" is refused. The answer shows the time it will go off.
* "Remind me in 10 minutes to turn off the Wi-Fi" only reminds you. It does not touch the Wi-Fi.
* A timer keeps running after Reflex exits, and is lost if the PC restarts. `reflex undo` cancels it.
* A window is found by its app name or a word in its title. If none matches, Reflex says so and does not pick another. On Ubuntu, GNOME gives programs no way to move other programs' windows.
* Tried for real on Windows 11: arranging a test window, power mode, Bluetooth on and off, a screenshot and a timer. Not tried for real: sleep, restart and shut down on either system, and Bluetooth, power mode and timers on Ubuntu (their tests use a simulated computer).

## Acting inside an app (CSE499B, rung R2)

Ask for something in a window that is already open, for example `reflex run "Make the first line bold in Word"`. Reflex reads that window's controls (Windows UI Automation, Linux AT-SPI), asks the model which to use and checks the result. It never clicks by screen position. On Ubuntu it needs `python3-gi`, `gir1.2-atspi-2.0` and a virtual environment made with `--system-site-packages`.

* Desktop apps only: it cannot select text in a browser's editor. For web pages see the next section.
* Name the app in the request. It never acts on terminals or on its own window, and skips password fields.
* It asks first before pressing an ordinary button, replacing text, or using a toggle your request does not name.
* `reflex undo` puts toggles and text fields back, and says so when the app does not follow.
* Tried: Word and File Explorer on Windows 11, and a small GTK 3 test window on Ubuntu 24.04. Not tried: a real GNOME desktop, GTK 4 apps, Ubuntu 26.04.
* Limits: the local model can add a click you did not ask for, "open X, then click Y" does not work yet, and control names are matched in English.

## Clicking and typing on web pages (CSE499B)

Name the website and what to do, for example `reflex run "go to wikipedia.org, type Dhaka in the search box and press Search"`. Reflex opens the page in its own browser window, reads its controls, asks the local model which to use, and tells you where the page ended up and how its text starts. "The steps ran" does not mean the page did what you wanted: read where it ended up.

Set it up once: `pip install -e ".[web]"` and `playwright install chromium`.

* It is used when the request has a website (`https://...`, `www....` or a name ending such as `.com` or `.org`, at the start or after "on", "at", "to", "open" or "visit") and one of the words click, press, tap, fill, type, tick, untick, select or choose. "open wikipedia.org" still opens your normal browser.
* The browser window opens in front of your terminal; click back to the terminal to answer a question.
* The browser starts empty, so you are not logged in anywhere, and it closes when the request ends. The next request starts again from the address.
* It asks before typing into a field and before pressing a button or a link to another site. `-y` does not approve those presses. Following the site's own links is not asked.
* A button that sends or buys something ("Submit", "Order", "Sign up") is left out unless your request says to. It goes by a list of words, so a sending button called "Go" or "Continue" is only asked about.
* It stops if the page moves to a site you did not name, or if a control changes after you approved it. It never looks at your screen for a web page.
* Not covered: logins, password and file fields, downloads (use "download ..."), pressing Enter when there is no button, frames, and follow-up requests on the same page. What was done on a page cannot be undone.
* A button that appears only after you type can be missed. On DuckDuckGo the model typed the search and then pressed an unrelated button, so the search did not run.
* Tried with Qwen3 8B on Windows 11: a Wikipedia search, links on example.com and python.org and a test order form on httpbin.org ended as asked; the DuckDuckGo search did not. Not tried: the window (`reflex gui`), Ubuntu.

## Clicking something only the screen shows (CSE499B, rung R3)

Some apps draw their own buttons, so there are no controls to read. For one click on one named thing, for example `reflex run "click Export in the drawing board"`, Reflex takes a picture of that window, asks a local vision model where the thing is, rests the mouse pointer on it for about a second, gives your window back and then asks you. Only after a yes does it look again and click.

Set it up once: `pip install -e ".[vision]"` and `ollama pull lfm3-vl:2b` (1.5 GB). The model is `vision_model` in `reflex.toml`.

* Watch the pointer: the spot is shown before the question, and your window may cover it once the question appears. In our test the model found 39 of 50 real controls and wrongly "found" 6 of 30 that were not there.
* `-y` does not approve this click, and it cannot be undone. Reflex cannot check what the click did.
* It does not click if the window moved, something covers the spot, or the model no longer finds the thing there.
* It is used when you ask to click or press one thing and rung R2 finds no control for it. Put a name in quotes if it is not understood, for example one with "and" in it. "press Enter" and other keys are not clicks.
* The picture stays in memory and goes only to Ollama on this computer. It is never saved, and a remote model is refused.
* Windows, and Linux on X11. Not on Wayland, which includes the Ubuntu 26.04 desktop.
* Tried: a test window with drawn buttons on Windows 11 and on a virtual X11 screen in WSL Ubuntu 24.04. The Windows tests ran at 150% display scaling on one monitor. Not tried: other scaling, two monitors, a real Linux desktop. The yes was given by the test itself, not yet typed by a person.

## Using a model

Reflex plans with a model that runs on your own computer. In `reflex.toml` (these are the shipped defaults):

```toml
[llm]
provider = "auto"             # the local model if Ollama is running, otherwise the offline planner
ollama_model = "qwen3.5:9b"   # ollama pull qwen3.5:9b ; for cards with 8 GB or less: qwen3:4b
ollama_constrain = true       # the output must fit our tool catalogue (reflex/llm/grammar.py)
```

Use `provider = "ollama"` to require the model (an error instead of the offline fallback), and `reflex --provider ollama run "..."` for a single command. Setup steps are in `docs/SETUP.md`, section 4. No key, no account and no network are needed.

Another local OpenAI-compatible server (llama.cpp `llama-server`, LM Studio, vLLM):

```toml
[llm]
provider = "openai_compat"
base_url = "http://127.0.0.1:8080/v1"
model = "your-model-name"
```

Hosted Claude is still there as an optional comparison (`provider = "anthropic"`, `pip install -e ".[llm]"`, key in `ANTHROPIC_API_KEY`; never commit keys), but no result in this repository uses it.
