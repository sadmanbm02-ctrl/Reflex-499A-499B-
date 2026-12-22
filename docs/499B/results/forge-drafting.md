# Tool Forge drafting model, 22 December 2026

`python -m bench.forge_drafts MODEL`: 9 development requests (4 Windows, 5 Linux/GNOME),
two drafts allowed. Preview only: settings were read, none was changed. RTX 5070 Ti, Ollama
0.40.25. "Right" means the draft would change exactly the wanted setting to the wanted value
(or, for the one question, change nothing). One run per row.

| Version | Model | Right first try | Right within two |
|---|---|---|---|
| First reply schema | nemotron-3.5-bolt:e4b | | 3 of 9 |
| | qwen3:8b | | 0 of 9 |
| | mimo-v2.6:9b | | 0 of 9 |
| Fixed reply schema | nemotron-3.5-bolt:e4b | 6 | 6 of 9 |
| | qwen3:8b | 2 | 3 of 9 |
| | mimo-v2.6:9b | 2 | 2 of 9 |
| Unused arguments dropped before name check, one prompt line added | nemotron-3.5-bolt:e4b | 5 | 9 of 9 |
| | qwen3:8b | 1 | 3 of 9 |
| Two more prompt lines; the script stops where `reflex forge` does | nemotron-3.5-bolt:e4b | 8 | 9 of 9 |

`forge_model` stays `nemotron-3.5-bolt:e4b`.

These requests were used to fix the schema and prompt, so the numbers are not an independent
score. The report's figure must come from the separate 8-task forge suite, which shares no
request with this set.
