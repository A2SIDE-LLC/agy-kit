#!/usr/bin/env python3
"""agy PreInvocation hook: when a context compaction is detected, inject a one-time
"current state" summary (git status, files edited, recent commands).

Compaction throws away the file contents the agent had read, and agents tend to re-read
the same files afterwards. This gives them just enough to continue without that.

Detection: the last model call's (input + cache) tokens fell below half of the previous
call's, and the previous call was over 100k.
"""
import json, os, subprocess, sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.environ.get("AGY_KIT_COMPACT_LOG") or os.path.join(KIT, "logs", "after_compact.log")


def out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False)); sys.exit(0)


try:
    ev = json.load(sys.stdin)
except Exception:
    out({})
tp, conv = ev.get("transcriptPath") or "", ev.get("conversationId") or "x"
cwd = ev.get("cwd") or (ev.get("workspacePaths") or [""])[0]
if not tp or not os.path.exists(tp):
    out({})


def planner_tail(path, nbytes=400_000):
    with open(path, "rb") as f:
        f.seek(0, 2); n = f.tell(); f.seek(max(0, n - nbytes))
        data = f.read().decode("utf-8", "ignore")
    res = []
    for l in data.splitlines():
        if '"PLANNER_RESPONSE"' not in l or '"input_tokens"' not in l:
            continue
        try:
            d = json.loads(l)
        except Exception:
            continue
        res.append((d.get("step_index"), d["input_tokens"] + d.get("cache_read_tokens", 0)))
    return res


pr = planner_tail(tp)
if len(pr) < 2:
    out({})
(_, prev), (last_idx, last) = pr[-2], pr[-1]
if not (prev > 100_000 and last < prev * 0.5):
    out({})

# fire once per compaction
state_dir = os.path.join(ev.get("artifactDirectoryPath") or "/tmp", "scratch")
os.makedirs(state_dir, exist_ok=True)
sf = os.path.join(state_dir, ".agykit_compact.json")
try:
    st = json.load(open(sf))
except Exception:
    st = {}
if st.get(conv) == last_idx:
    out({})
st[conv] = last_idx
json.dump(st, open(sf, "w"))


def sh(args):
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


edits, cmds = {}, []
for l in open(tp, errors="ignore"):
    if '"tool_calls"' not in l:
        continue
    try:
        d = json.loads(l)
    except Exception:
        continue
    for c in d.get("tool_calls") or []:
        a = c.get("args") or {}
        if c.get("name") in ("edit_file", "write_file"):
            p = a.get("TargetFile") or a.get("Path") or a.get("FilePath") or a.get("AbsolutePath")
            if p:
                edits[p] = edits.pop(p, 0) + 1
        elif c.get("name") == "run_command" and a.get("CommandLine"):
            cmds.append(str(a["CommandLine"])[:160])

status = "\n".join(sh(["git", "status", "--short"]).splitlines()[:40])
stat = "\n".join(sh(["git", "diff", "--stat"]).splitlines()[-25:])
recent = list(edits.items())[-30:]
msg = [
    "[agy-kit] The context was just compacted, so file contents and command output you read earlier are gone. "
    "Below is the current state of the workspace.",
    "Before re-reading anything: ask the ask_code tool for locations/structure first, and read_file only the range "
    "you are about to edit. Do not redo work that is already done.",
    f"Workspace: {cwd}",
    "## git status --short (max 40 lines)\n" + (status or "(clean)"),
    "## git diff --stat\n" + (stat or "(none)"),
    "## Files edited in this conversation (last 30, count)\n" + ("\n".join(f"- {p} x{n}" for p, n in recent) or "(none)"),
    "## Last 5 commands\n" + ("\n".join(f"- {c}" for c in cmds[-5:]) or "(none)"),
]
try:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"conv": conv, "step": last_idx, "prev": prev, "last": last, "edits": len(edits)}) + "\n")
except OSError:
    pass
out({"injectSteps": [{"systemMessage": {"systemMessage": "\n\n".join(msg)}}]})
