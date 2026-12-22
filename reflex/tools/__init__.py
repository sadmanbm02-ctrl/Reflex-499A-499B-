"""
The built-in tool catalogue (proposal Table 5).

Importing this package registers every tool in ``REGISTRY``. Areas:

    apps.*       open, close, list
    files.*      find, make_dir, move, copy, rename, trash, delete (blocked),
                 zip, unzip, read_text, write_text, open, organize_by_type
    settings.*   get_volume, set_volume, mute, set_brightness, set_dark_mode, set_wifi
    info.*       system, top_processes, end_process, ip_address
    power.*      lock, battery
    web.*        open_url, search, read, download
    data.*       fetch, info, split, train, predict          (CSE499B, needs [ml])
    ai.*         ask                                          (CSE499B)
    clipboard.*  copy, paste
    notify.*     send

CSE499B adds in-app control (R2), Bluetooth, window arrangement and browser
page actions (Playwright) to reach 45+ tools.
"""

from reflex.tools import (  # noqa: F401  (importing registers the tools)
    ai,
    apps,
    clipboard,
    data,
    files,
    info,
    notify,
    power,
    settings,
    ui,
    web,
)
from reflex.tools.registry import REGISTRY, Tool, catalogue, get_tool, register

__all__ = ["REGISTRY", "Tool", "catalogue", "get_tool", "register"]
