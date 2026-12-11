#!/usr/bin/env python3
"""ask_code — an MCP server for agy (Antigravity CLI) lanes.

Hands "where is X / who calls Y / which files own Z" lookups to a small, read-only
Claude Code subprocess (`claude -p`, Haiku by default) and returns only a short answer
with `file:line` references, so the agy context keeps a few lines instead of whole files.

stdio JSON-RPC (MCP 2025-03-26), no dependencies.

Environment:
  ASK_CODE_MODEL    model for `claude -p` (default: haiku)
  ASK_CODE_TIMEOUT  seconds per question (default: 240)
  ASK_CODE_ROOTS    colon-separated folders; if set, only these may be searched and the
                    helper runs with --restricted
  ASK_CODE_HOME     HOME used for the `claude` subprocess (default: the real home of the
                    current user — useful when agy runs with a separate profile HOME)
  ASK_CODE_LOG      log file (default: <kit>/logs/ask_code.log)
"""
import json, os, pwd, subprocess, sys, time

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.environ.get("ASK_CODE_LOG") or os.path.join(KIT, "logs", "ask_code.log")
MODEL = os.environ.get("ASK_CODE_MODEL", "haiku")
TIMEOUT = int(os.environ.get("ASK_CODE_TIMEOUT", "240"))
MAX_OUT = 4000
ROOTS = [os.path.realpath(r) for r in os.environ.get("ASK_CODE_ROOTS", "").split(":") if r]
REAL_HOME = os.environ.get("ASK_CODE_HOME") or pwd.getpwuid(os.getuid()).pw_dir

SYS = (
    "You are a code-lookup helper for another coding agent. Answer by checking the code yourself "
    "with Read/Grep/Glob. Keep it short: conclusion first, evidence as `path:line`. Quote code only "
    "where needed, at most 15 lines. Never copy whole files. If you could not confirm something, say "
    "so. Do not modify files. Answer in the language of the question."
)

TOOL = {
    "name": "ask_code",
    "description": (
        "Ask another model to investigate a lookup question about the codebase and get a short answer "
        "(e.g. 'where is X defined and who calls it', 'which files implement feature Y', "
        "'where does error message Z come from'). Use this BEFORE opening files to get locations and a "
        "summary. Use read_file only for the exact range you are about to edit."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "What you want to know. Be specific."},
            "path": {"type": "string", "description": "Absolute path of the repository / workspace to search"},
        },
        "required": ["question", "path"],
    },
}


def log(rec):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def ask(question, path):
    if not os.path.isabs(path) or not os.path.isdir(path):
        return f"path is not an absolute directory: {path}", True
    if ROOTS:
        rp = os.path.realpath(path)
        if not any(rp == r or rp.startswith(r + os.sep) for r in ROOTS):
            return f"only these folders may be searched here: {', '.join(ROOTS)}", True
    t0 = time.time()
    cmd = ["claude", "-p", "--model", MODEL, "--output-format", "json",
           *(["--restricted", "--strict-mcp-config"] if ROOTS else []),
           "--allowedTools", "Read", "Grep", "Glob",
           "--disallowedTools", "Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Agent",
           "--append-system-prompt", SYS, "--", question]
    env = dict(os.environ)
    env["HOME"] = REAL_HOME  # agy profiles with their own HOME would otherwise hide the claude login
    try:
        p = subprocess.run(cmd, cwd=path, capture_output=True, text=True, timeout=TIMEOUT, env=env,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return "`claude` (Claude Code CLI) is not installed or not on PATH.", True
    except subprocess.TimeoutExpired:
        log({"t": t0, "q": question[:200], "path": path, "err": "timeout"})
        return f"timed out ({TIMEOUT}s). Narrow the question.", True
    try:
        j = json.loads(p.stdout)
        text = j.get("result") or ""
        is_err = bool(j.get("is_error"))
    except Exception:
        text, is_err = (p.stdout or p.stderr)[-1500:], True
    if len(text) > MAX_OUT:
        text = text[:MAX_OUT] + "\n…(truncated)"
    log({"t": t0, "sec": round(time.time() - t0, 1), "q": question[:200], "path": path,
         "chars": len(text), "err": is_err})
    return text, is_err


def send(msg):
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except json.JSONDecodeError:
        continue
    mid, method = req.get("id"), req.get("method", "")
    if mid is None:
        continue  # notification
    if method == "initialize":
        ver = (req.get("params") or {}).get("protocolVersion", "2025-03-26")
        send({"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": ver, "capabilities": {"tools": {}},
            "serverInfo": {"name": "ask-code", "version": "0.2"}}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [TOOL]}})
    elif method == "tools/call":
        a = (req.get("params") or {}).get("arguments") or {}
        text, err = ask(str(a.get("question", "")), str(a.get("path", "")))
        send({"jsonrpc": "2.0", "id": mid, "result": {
            "content": [{"type": "text", "text": text}], "isError": err}})
    elif method == "ping":
        send({"jsonrpc": "2.0", "id": mid, "result": {}})
    else:
        send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method: {method}"}})
