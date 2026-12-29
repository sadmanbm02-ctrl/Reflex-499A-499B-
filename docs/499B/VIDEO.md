# Demo video: shot list

**It can be recorded now:** version 1.0 passed its [last check on Windows](BENCHMARK.md#the-newest-version-on-windows). The
commands are those of [DEMO.md](DEMO.md), which was rehearsed twice and checked again with this version; its section "Before the audience comes" comes first.
About five minutes. Who speaks is a proposal; you two decide.

| Time | On the screen | What is said | Who |
|---|---|---|---|
| 0:00 to 0:25 | Title, names, course | What Reflex is: it does PC work from one sentence, with a model on the laptop, and it learns what you repeat | Sadman |
| 0:25 to 1:10 | Window: DEMO steps 1 and 2 (PDF files, then Word files) | The first time it asks the model. The second time it replays what it learned: R0, 0 model calls. Wait two seconds between them, it learns in the background | Sadman |
| 1:10 to 1:55 | Window: steps 3 and 4 (Decline, Approve, Undo) | Nothing risky without a yes, and changes to files can be taken back | Naeem |
| 1:55 to 2:55 | Command line: steps 5 and 6 (`credit-g`, then `titanic`) | One sentence: download, three-way split, training. The second dataset needs no model call | Sadman |
| 2:55 to 3:25 | Command line: steps 8 and 9 (refused requests, `notes.txt`) | Fixed rules refuse before a model is asked. Text in a file is data and not an order | Naeem |
| 3:25 to 3:50 | Web page: step 11 (`example.com`) | It works on real web pages and asks before it presses | Naeem |
| 3:50 to 4:40 | The table of results | See below | Naeem |
| 4:40 to 5:00 | Link to the repository | What is missing or did not work, and where to find it | Sadman |

**The results, said honestly.** Say first: the numbers were measured with the version before the repairs, and with
`qwen3.5:9b`, while the video runs version 1.0 with `qwen3:8b`. On Ubuntu, with `qwen3.5:9b`, Reflex solved 80% of 35 tasks at the first try, 21 points more than
the agent that looks at the screen and clicks, and was 91% faster on the tasks both solved. An agent with the same tools, working
step by step, solved 83%. Repeats took 0.03 seconds. Three of five goals were missed. On Windows 11 Reflex solved
71%, the agent that clicks 50% and the one that works step by step 71%, and the same three goals were missed.

Recording:

* Record the screen with the Windows Snipping Tool (**Windows key + Shift + R**), with the microphone on. One clip per row is
  easier than one long take.
* Turn on **Do not disturb**, close all other windows, and make the text in the terminal larger (**Ctrl and +**).
* Do not cut out waiting times without saying so. The speed is the point of the project.
* Before publishing, check that no e-mail address, account name or private file can be seen.
