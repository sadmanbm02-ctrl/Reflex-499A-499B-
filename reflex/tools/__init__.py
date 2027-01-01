"""
The built-in tool catalogue (proposal Table 5).

Importing this package registers every tool in ``REGISTRY``. Areas:

    apps.*       open, close, list, window (Windows only), windows
    files.*      find, make_dir, move, copy, rename, trash, delete (blocked),
                 zip, unzip, read_text, write_text, open, organize_by_type
    settings.*   read, get_volume, set_volume, mute, set_brightness, set_dark_mode, set_wifi,
                 set_bluetooth, set_power_mode
    info.*       system, top_processes, end_process, ip_address
    power.*      lock, battery, sleep, restart, shut_down
    web.*        open_url, search, read, download
    data.*       fetch, info, split, train, predict          (CSE499B, needs [ml])
    ai.*         ask                                          (CSE499B)
    clipboard.*  copy, paste
    notify.*     send, timer
    screen.*     capture
    pc.*         check                                        (v1.1)
    files.*      to_table: papers into a checked table, in papers.py (v1.1, needs [papers])
    pdf.*        join, pages; also photos.change and files.shrink, in workshop.py (v1.1,
                 need [papers])

In-app, web page and screen clicks (R2, R3) are registered in ui.py but hidden from the planner.
"""

from reflex.tools import (  # noqa: F401  (importing registers the tools)
    ai,
    apps,
    check,
    clipboard,
    data,
    files,
    info,
    notify,
    papers,
    power,
    rules,
    screen,
    settings,
    ui,
    web,
    workshop,
)
from reflex.tools.registry import REGISTRY, Tool, catalogue, get_tool, register

__all__ = ["REGISTRY", "Tool", "catalogue", "get_tool", "register"]
