#!/usr/bin/env python3
"""Called by bin/agyk right before agy starts, with agy's own arguments.

Headless agy auto-rejects MCP tools that are not in the allow list. When a lane passes its
own `--settings <file.json>`, that file replaces the global allow list for the session, so
ask_code would be rejected. This adds `mcp(ask-code/ask_code)` to every settings FILE given
on the command line (inline JSON is left alone). Prints nothing; never blocks agy.
"""
import json, os, sys

RULE = "mcp(ask-code/ask_code)"
a = sys.argv[1:]
paths = []
for i, x in enumerate(a):
    if x == "--settings" and i + 1 < len(a):
        paths.append(a[i + 1])
    elif x.startswith("--settings="):
        paths.append(x.split("=", 1)[1])
for p in paths:
    if not os.path.isfile(p):
        continue
    try:
        s = json.load(open(p))
        al = s.setdefault("permissions", {}).setdefault("allow", [])
        if RULE not in al:
            al.append(RULE)
            json.dump(s, open(p, "w"), ensure_ascii=False, indent=2)
    except Exception:
        pass
