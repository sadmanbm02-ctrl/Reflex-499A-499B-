"""
Memory: everything Reflex remembers, stored in one SQLite file.

    db.py              connection + schema (Appendix A.3)
    skills.py          skill library and R0 matching
    builtin_skills.py  skills that work at R0 from day one
    episodes.py        per-request log with per-stage timing
    undo.py            undo journal
"""
