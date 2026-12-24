# Can the local vision models point at things on the test desktop? (25 December 2026)

This was gate a for the model of B1, the screenshot agent. `python -m bench.pointing qwen3.5:9b lfm3-vl:2b` shows
the model a picture of the whole screen (1280x800) and asks it, with the prompt and the reply form of B1, to click on
one thing. There are 56 things in seven pictures of the Ubuntu test desktop (`bench/screens`): the empty desktop,
Calculator, Settings, Writer, Files, Text Editor and the browser. Their places were measured by hand, because the
accessibility tree is 10 to 40 pixels off in GTK 4 apps and LibreOffice. A click counts when it lands inside the thing.

| Model | 0-1000 across the picture | in pixels | Median time per click (0-1000) |
|---|---|---|---|
| `qwen3.5:9b` | **53 of 56** | 4 of 56 | 1.49 s |
| `lfm3-vl:2b` | **53 of 56** | 2 of 56 | 0.35 s |

* Both models answer in 0-1000 even when the prompt asks for pixels: 41 of the 52 misses of `qwen3.5:9b` in the
  pixel column are right within 25 pixels when they are read as 0-1000. B1 already uses 0-1000, so nothing changes.
* The misses: `qwen3.5:9b` took the desktop icons of the browser and of the file manager for others, and did not
  click for "centre the text". `lfm3-vl:2b` missed the search button in Settings and the desktop icons of the text
  editor and the file manager.
* The icons on the panel are small pictures without a name, so both models are weakest there.
* One run each, temperature 0, thinking off, Ollama 0.40.22 on an RTX 5070 Ti (12 GB).

What this does not show: whether a model can choose the right next step. That is tested on the practice tasks.
