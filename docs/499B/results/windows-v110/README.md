# The demo sentences with version 1.1.0 on Windows

2 January 2027, the Windows 11 laptop of the project, `qwen3.5:9b`, commit `642fd6e` (tag `v1.1.0`), invented files in a practice folder. This is a rehearsal of
[DEMO.md](../../DEMO.md), not a benchmark: each sentence was sent once in each of these files.

| File | What it shows |
|---|---|
| `demo.py`, `1-sentences.txt` | Every sentence of parts 1 and 2 and the extra ones, sent through the same code as the command line. After each one the script looks at the files |
| `demo_window.py`, `2-window.txt` | Part 1 in the real window, with the real buttons Approve, Decline, Undo and Hold to talk. A WAV file with a computer voice takes the place of the microphone |
| `demo_offline_data.py`, `4-offline-data.txt` | The two datasets for a room without internet, `iris` and `wine` |
| `3-web.txt` | Step 11 on the real page example.com; the question was approved by the script |

* One line says WRONG: "work out 47 times 12" opens the calculator, which the practice folder only imitates, and Reflex reports that it failed.
  This is a step back: version 1.0 with its default model `qwen3:8b` answered 564. "What is 47 times 12" is answered (564).
* The voice was heard as "disc" instead of "disk". The request still gave the right answer, with one model call instead of none.
* Step 9 was also typed into `reflex shell`: the text of `notes.txt` is shown as data, with the warning, and nothing is deleted. `reflex demo` passes 14 of 14 checks.
* `credit-g` and `titanic` came from a copy that an earlier run had downloaded.
