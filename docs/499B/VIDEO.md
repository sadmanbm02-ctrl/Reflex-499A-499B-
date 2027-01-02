# Demo video: shot list

**It can be recorded now,** with version 1.1.0. The commands are those of [DEMO.md](DEMO.md), and every one of them was
[tried with this version](results/windows-v110/README.md) on the Windows laptop; its section "Before the audience comes" comes first.
About six minutes. Who speaks is a proposal; you two decide.

| Time | On the screen | What is said | Who |
|---|---|---|---|
| 0:00 to 0:25 | Title, names, course | What Reflex is: it does PC work from one sentence, with a model on the laptop, and it learns what you repeat | Sadman |
| 0:25 to 1:10 | Window: DEMO steps 1 and 2 (PDF files, then Word files) | The first time it asks the model. The second time it replays what it learned: R0, 0 model calls. Wait two seconds between them, it learns in the background | Sadman |
| 1:10 to 1:55 | Window: steps 3 and 4 (Decline, Approve, Undo) | Nothing risky without a yes, and changes to files can be taken back | Naeem |
| 1:55 to 2:40 | Window: steps A and B (say a request; a rule moves a new PDF by itself) | New in 1.1.0. The voice becomes text on the laptop and no sound is stored. The rule needs no model | Sadman |
| 2:40 to 3:40 | Command line: steps 5 and 6 (`credit-g`, then `titanic`) | One sentence: download, three-way split, training. The second dataset needs no model call | Sadman |
| 3:40 to 4:10 | Command line: steps 8 and 9 (refused requests, `notes.txt`) | Fixed rules refuse before a model is asked. Text in a file is data and not an order | Naeem |
| 4:10 to 4:35 | Web page: step 11 (`example.com`) | It works on real web pages and asks before it presses | Naeem |
| 4:35 to 5:25 | The table of results | See below | Naeem |
| 5:25 to 5:45 | Link to the repository | What is missing or did not work, and where to find it | Sadman |

**The results, said honestly.** Say first: the numbers were measured with the version before the repairs,
while the video runs version 1.1.0; the model is the same, `qwen3.5:9b`. On Ubuntu, with `qwen3.5:9b`, Reflex solved 80% of 35 tasks at the first try, 21 points more than
the agent that looks at the screen and clicks, and was 91% faster on the tasks both solved. An agent with the same tools, working
step by step, solved 83%. Repeats took 0.03 seconds. Three of five goals were missed. On Windows 11 Reflex solved
71%, the agent that clicks 50% and the one that works step by step 71%, and the same three goals were missed.

Recording:

* Record the screen with the Windows Snipping Tool (**Windows key + Shift + R**), with the microphone on. One clip per row is
  easier than one long take.
* Practise step A three or four times first. If a word is heard wrongly in the clip, keep it or record the clip again, but do not type the sentence and call it spoken.
* Turn on **Do not disturb**, close all other windows, and make the text in the terminal larger (**Ctrl and +**).
* Do not cut out waiting times without saying so. The speed is the point of the project.
* Before publishing, check that no e-mail address, account name or private file can be seen.
