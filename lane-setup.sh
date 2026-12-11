#!/usr/bin/env bash
# Attach agy-kit to a single workspace instead of installing globally.
#   ./lane-setup.sh <workspace> <lane-settings.json>
# 1) <workspace>/.agents/hooks.json = after-compaction state hook (added to .git/info/exclude)
# 2) adds mcp(ask-code/ask_code) to the lane settings file's permissions.allow
# Run the lane with bin/agyk (or export AGY_CLI_AUTO_COMPACT_OVERRIDE=300K yourself).
set -euo pipefail
W=$(cd "$1" && pwd); S=$2
K=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W/.agents"
cat > "$W/.agents/hooks.json" <<EOF
{
  "agykit-after-compact": {
    "PreInvocation": [
      { "type": "command", "command": "python3 $K/hooks/after_compact.py", "timeout": 15 }
    ]
  }
}
EOF
if EX=$(git -C "$W" rev-parse --git-common-dir 2>/dev/null); then
  case $EX in /*) ;; *) EX=$W/$EX;; esac
  EX=$EX/info/exclude; mkdir -p "$(dirname "$EX")"
  grep -qx '.agents/' "$EX" 2>/dev/null || echo '.agents/' >> "$EX"
fi
python3 - "$S" "$W" <<'P'
import json, sys
p, w = sys.argv[1:]
try: d = json.load(open(p))
except FileNotFoundError: d = {"trustedWorkspaces": [w]}
a = d.setdefault("permissions", {}).setdefault("allow", [])
if "mcp(ask-code/ask_code)" not in a: a.append("mcp(ask-code/ask_code)")
json.dump(d, open(p, "w"), indent=2)
P
echo "agy-kit attached: $W"
