"""Allows ``python -m reflex ...`` to work exactly like the ``reflex`` command."""

from reflex.door import main

if __name__ == "__main__":
    raise SystemExit(main())
