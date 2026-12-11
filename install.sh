#!/usr/bin/env bash
# agy-kit installer. Safe to run more than once. Backs up every file it changes (*.bak-agykit).
#
#   ./install.sh                      # configure ~/.gemini
#   ./install.sh ~/.agy-profile2      # also configure other agy profile HOMEs (their .gemini)
#
# What it does, per profile:
#   1) config/hooks.json         + PreInvocation hook "agykit-after-compact"
#   2) config/mcp_config.json    + MCP server "ask-code"
#   3) antigravity-cli/settings.json  allow list + mcp(ask-code/ask_code)
#   4) GEMINI.md                 + lookup rules (between agy-kit markers, rest untouched)
# Then:
#   5) AGY_CLI_AUTO_COMPACT_OVERRIDE=300K in fish / bash / zsh startup files that exist
#   6) symlink bin/agyk into ~/.local/bin
set -e
K=$(cd "$(dirname "$0")" && pwd)
PROFILES=("$HOME/.gemini")
for p in "$@"; do PROFILES+=("${p%/}/.gemini"); done

for G in "${PROFILES[@]}"; do
  mkdir -p "$G/config" "$G/antigravity-cli"
  for f in config/hooks.json config/mcp_config.json antigravity-cli/settings.json GEMINI.md; do
    [ -s "$G/$f" ] && [ ! -e "$G/$f.bak-agykit" ] && cp "$G/$f" "$G/$f.bak-agykit"
  done
  python3 - "$G" "$K" <<'PY'
import json, os, re, sys
G, K = sys.argv[1:]
def load(p):
    try: return json.load(open(p)) if os.path.getsize(p) else {}
    except Exception: return {}
hp = G + '/config/hooks.json'; h = load(hp)
h["agykit-after-compact"] = {"PreInvocation": [{"type": "command", "command": f"python3 {K}/hooks/after_compact.py", "timeout": 15}]}
json.dump(h, open(hp, 'w'), ensure_ascii=False, indent=2)
mp = G + '/config/mcp_config.json'; m = load(mp)
m.setdefault('mcpServers', {})['ask-code'] = {"command": "python3", "args": [f"{K}/mcp/ask_code.py"]}
json.dump(m, open(mp, 'w'), indent=2)
sp = G + '/antigravity-cli/settings.json'; s = load(sp)
al = s.setdefault('permissions', {}).setdefault('allow', [])
if 'mcp(ask-code/ask_code)' not in al: al.append('mcp(ask-code/ask_code)')
json.dump(s, open(sp, 'w'), ensure_ascii=False, indent=2)
gp = G + '/GEMINI.md'
old = open(gp).read() if os.path.exists(gp) else ''
block = '<!-- agy-kit:start -->\n' + open(K + '/GEMINI-SNIPPET.md').read().strip() + '\n<!-- agy-kit:end -->\n'
old = re.sub(r'<!-- agy-kit:start -->.*?<!-- agy-kit:end -->\n?', '', old, flags=re.S)
open(gp, 'w').write((old.rstrip() + '\n\n' if old.strip() else '') + block)
PY
  echo "configured: $G"
done

LINE='AGY_CLI_AUTO_COMPACT_OVERRIDE=300K'
if [ -d "$HOME/.config/fish" ]; then
  mkdir -p "$HOME/.config/fish/conf.d"
  echo "set -gx AGY_CLI_AUTO_COMPACT_OVERRIDE 300K  # agy-kit" > "$HOME/.config/fish/conf.d/agy-kit.fish"
  echo "shell: fish conf.d/agy-kit.fish"
fi
for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
  [ -f "$rc" ] || continue
  grep -q '# agy-kit' "$rc" || { echo "export $LINE  # agy-kit" >> "$rc"; echo "shell: $rc"; }
done

mkdir -p "$HOME/.local/bin"
ln -sf "$K/bin/agyk" "$HOME/.local/bin/agyk"
echo "wrapper: ~/.local/bin/agyk  (use it for scripted/headless runs: shell startup files are not read there)"
command -v claude >/dev/null || echo "note: 'claude' (Claude Code CLI) not found — ask_code needs it; the rest works without."
