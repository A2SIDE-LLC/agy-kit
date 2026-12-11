#!/usr/bin/env python3
"""Measure agy token use per conversation since a time.

  python3 tools/agyana.py 2026-12-10T00:00:00 [~/.gemini ...]

Reads antigravity-cli transcripts and prints, per conversation: steps, total input
(input + cache read), cache hit rate, uncached input, output, cache collapses
(a step whose cache read fell below half its input), compactions, and repeated reads
of the same file range. Times are UTC. Note: since agy 1.5.27 `input_tokens` excludes
cached tokens, so total input = input_tokens + cache_read_tokens.
"""
import collections, datetime as dt, glob, json, os, sys

since = dt.datetime.fromisoformat(sys.argv[1])
roots = sys.argv[2:] or ["~/.gemini"]


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)


files = []
for r in roots:
    files += glob.glob(os.path.join(os.path.expanduser(r), "antigravity-cli/brain/*/.system_generated/logs/transcript_full.jsonl"))

tot = collections.Counter()
for f in files:
    if os.path.getmtime(f) < since.timestamp() - 24 * 3600:
        continue
    cid = f.split("/brain/")[1][:8]; first = None
    S = collections.Counter(); tools = collections.Counter(); reads = collections.Counter()
    prev = None; col = []; comp = 0; model = None
    for line in open(f, errors="ignore"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if first is None and d.get("type") == "USER_INPUT":
            first = d.get("content", "")[:80].replace("\n", " ")
        if d.get("type") != "PLANNER_RESPONSE" or "input_tokens" not in d:
            continue
        ts = t(d["created_at"])
        if ts < since:
            prev = (ts, d["input_tokens"] + d.get("cache_read_tokens", 0)); continue
        model = d.get("model"); c = d.get("cache_read_tokens", 0); i = d["input_tokens"] + c; o = d.get("output_tokens", 0)
        S["steps"] += 1; S["in"] += i; S["cache"] += c; S["out"] += o
        if prev:
            gap = (ts - prev[0]).total_seconds()
            if prev[1] > 20000 and i < prev[1] * 0.5:
                comp += 1
            elif prev[1] > 20000 and c < i * 0.5:
                col.append((ts.strftime("%H:%M"), i, int(gap)))
        prev = (ts, i)
        for tc in d.get("tool_calls", []) or []:
            tools[tc["name"]] += 1
            if tc["name"] in ("read_file", "view_file"):
                a = tc.get("args", {}); reads[(a.get("Path") or a.get("AbsolutePath"), a.get("StartLine"), a.get("EndLine"))] += 1
    if not S["steps"]:
        continue
    unc = S["in"] - S["cache"]; colsum = sum(x[1] for x in col)
    dup = sum(v - 1 for v in reads.values() if v > 1)
    print(f"\n[{cid}] {model} {first}\n steps {S['steps']}  input {S['in']/1e6:.2f}M  avg/step {S['in']/S['steps']/1e3:.0f}k  "
          f"cache hit {S['cache']/max(S['in'],1)*100:.1f}%  uncached {unc/1e3:.0f}k  output {S['out']/1e3:.0f}k")
    print(f" cache collapses {len(col)} ({colsum/1e3:.0f}k, {colsum/max(unc,1)*100:.0f}% of uncached)  compactions {comp}  repeated reads {dup}")
    if col:
        print(" collapses (time, tokens, gap s):", col[:8])
    print(" tools:", tools.most_common(7))
    for k in S:
        tot[k] += S[k]
    tot["col"] += len(col); tot["colsum"] += colsum
print(f"\n== total steps {tot['steps']}  input {tot['in']/1e6:.1f}M  hit {tot['cache']/max(tot['in'],1)*100:.1f}%  "
      f"uncached {(tot['in']-tot['cache'])/1e6:.2f}M  collapses {tot['col']} ({tot['colsum']/1e6:.2f}M)")
