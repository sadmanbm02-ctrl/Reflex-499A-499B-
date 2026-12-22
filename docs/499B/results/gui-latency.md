# Window vs command line (CSE499B)

`python -m bench.gui_latency`, 22 December 2026, Windows 11 laptop, Python 3.12, local
Qwen3 8B already loaded, sandbox adapter, 10 repeats. Median milliseconds from asking to
the result on screen.

| Request | Rung | Window | `reflex run`, result shown | `reflex run`, process exit |
|---|---|---|---|---|
| set the volume to 20% | R0 | 36 | 416 | 471 |
| What is using my RAM? | R0 | 451 | 935 | 994 |
| Set the volume to 30% and turn on dark mode | R1 | 822 | 1169 | 1222 |

The window saves about 350 to 480 ms per request because Reflex stays loaded. It includes
the window's 30 ms polling step. The RAM report's own time is mostly the tool.
This compares two front ends of Reflex. It does not compare Reflex with another agent.
