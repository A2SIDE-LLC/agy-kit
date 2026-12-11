# agy-kit

Spend less of your quota on long agy (Antigravity CLI) runs. agy-kit only uses agy's own
features: hooks, MCP and environment variables. It does not patch agy and does not touch your
account.

[한국어 설명은 아래에 있습니다.](#한국어)

## Why

Every agy step re-sends the whole conversation. In our runs the cache hit rate was already
about 97%, but quota usage still seemed to follow the total input tokens (cached or not). So
the real cost is how big the context gets before compaction. By default agy compacts at a
percentage of a very large window, so a long task carries several hundred thousand tokens on
every step.

agy-kit does three things:

| Part | What it does |
|---|---|
| **Fixed compaction size** (`AGY_CLI_AUTO_COMPACT_OVERRIDE=300K`) | Compacts at about 300K tokens instead of at a percentage. This is the biggest saving. |
| **After-compaction hook** (`hooks/after_compact.py`) | After compaction, adds one short note: git status, files edited and recent commands. The agent can carry on without re-reading the whole repository. |
| **`ask_code` MCP tool** (`mcp/ask_code.py`) | Sends lookups like "where is X / who calls Y" to a cheap, read-only helper. The agent gets a few lines with `file:line` instead of whole files. |

There is also `tools/agyana.py`, which measures the effect on your own transcripts.

### What we measured

These are long coding tasks on our own projects (Rust, 1–3 hours each). The tasks were
different, so read this as a rough comparison, not a controlled test.

| | Avg context per step | Input per task | Cache hit |
|---|---|---|---|
| Before: `neon-xhigh`, compaction at 70% | ~410K | ~74M | ~97% |
| After: `neon-medium`, compaction at 300K + agy-kit | ~130K | ~18M | ~97% |

The reasoning level changed at the same time (xhigh → medium), so not all of the drop comes
from agy-kit. The context size per step is mostly set by the compaction limit, though. Check
your own numbers with `tools/agyana.py`.

## Install

Requirements:
- agy (Antigravity CLI)
- Python 3
- git
- Optional: [Claude Code](https://claude.com/claude-code) (`claude` on PATH), needed only for
  `ask_code`. The helper runs `claude -p --model haiku` with Read/Grep/Glob only. It never
  edits files and never runs commands.

```bash
git clone https://github.com/A2SIDE-LLC/agy-kit ~/agy-kit
cd ~/agy-kit
./install.sh                      # configures ~/.gemini
./install.sh ~/.agy-profile2      # also configures other profile HOMEs, if you use them
```

`install.sh` can be run more than once. Before it changes a file, it backs that file up as
`*.bak-agykit`. It does the following:

- adds the hook, the `ask-code` MCP server and its allow rule to each profile
- adds the lookup rules to `GEMINI.md`, between `agy-kit` markers (the rest of the file is left
  as it is)
- sets `AGY_CLI_AUTO_COMPACT_OVERRIDE=300K` in the fish, bash and zsh startup files you have
- links `bin/agyk` into `~/.local/bin`

## Use

**Interactive:** just run `agy` as usual. Your shell sets the compaction size, and the hook and
MCP server are installed globally.

**Scripts and headless runs:** use `agyk` instead of `agy`. Non-interactive scripts don't read
your shell startup files, so `agyk` sets the compaction size itself. It also overrides a
percentage passed in by the caller. Its arguments are the same as agy's:

```bash
agyk -p "Read LANE.md and do it to the end." \
     --model gemini-4-neon-medium --settings ./lane-settings.json
```

If you pass `--settings <file.json>`, that file replaces the global allow list for the session.
Headless agy then silently rejects `ask_code`. `agyk` fixes this by adding the rule to the file
first.

**One workspace only:** `./lane-setup.sh <workspace> <lane-settings.json>` installs the hook for
that workspace (`.agents/`, kept out of git) and allows `ask_code` in that settings file.
`ask_code` still has to be registered once with `install.sh`.

**Measure:**

```bash
python3 tools/agyana.py 2026-12-10T00:00:00            # UTC, reads ~/.gemini
python3 tools/agyana.py 2026-12-10T00:00:00 ~/.gemini ~/.agy-profile2/.gemini
```

For each conversation it prints:

- steps and total input
- average context per step and cache hit rate
- cache collapses (a step where the cache read fell below half of the input)
- compactions
- repeated reads of the same file range

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `AGY_KIT_COMPACT` | `300K` | compaction size `agyk` enforces |
| `AGY_BIN` | `agy` on PATH | the agy binary `agyk` runs |
| `ASK_CODE_MODEL` | `haiku` | model for the lookup helper |
| `ASK_CODE_TIMEOUT` | `240` | seconds per lookup |
| `ASK_CODE_ROOTS` | (none) | `a:b`: only these folders may be searched, and the helper runs `--restricted` |
| `ASK_CODE_HOME` | your real home | HOME for `claude`. agy profiles that use their own HOME would otherwise hide your Claude login. |

Logs go to `logs/` inside the kit.

## Notes

- **Picking the size:** 300K worked well for us. A smaller value compacts more often, and every
  compaction drops what the agent had read. Raise it if your tasks keep losing their thread.
- **Cost:** `ask_code` uses your Claude Code plan (Haiku). A lookup usually takes 10–30 seconds.
- **No cache-warming pings:** agy-kit does not send keep-alive requests to keep the cache warm.
  In our tests they saved little.
- **Uninstall:** restore the `*.bak-agykit` files, delete
  `~/.config/fish/conf.d/agy-kit.fish`, the `# agy-kit` line in `.bashrc`/`.zshrc`, and
  `~/.local/bin/agyk`.

## License

MIT. agy-kit is a community tool. It is not affiliated with Google or Anthropic.

---

## 한국어

agy(Antigravity CLI)로 오래 걸리는 작업을 돌릴 때 할당량을 덜 쓰게 해 주는 도구예요. agy에
원래 있는 기능(훅, MCP, 환경변수)만 써요. agy를 고치지 않고, 계정도 건드리지 않아요.

### 왜 필요한가요

agy는 걸음마다 대화 전체를 다시 보내요. 저희가 돌려 보니 캐시 적중률은 이미 97% 안팎이었어요.
그런데도 할당량은 캐시 여부와 상관없이 전체 입력량을 따라 줄어드는 것처럼 보였어요. 그래서 결국
비용을 정하는 건 압축하기 전까지 대화가 얼마나 커지느냐예요. 기본 설정은 아주 큰 창의 몇 %에서
압축해요. 그래서 긴 작업에서는 걸음마다 수십만 토큰을 들고 다녀요.

| 구성 | 하는 일 |
|---|---|
| **압축 크기 고정** (`AGY_CLI_AUTO_COMPACT_OVERRIDE=300K`) | %가 아니라 약 30만 토큰에서 압축해요. 가장 크게 아껴 줘요. |
| **압축 뒤 상태 훅** | 압축 직후에 git 상태, 고친 파일, 최근 명령을 한 번 짧게 넣어 줘요. 저장소를 처음부터 다시 읽지 않고 이어 갈 수 있어요. |
| **`ask_code` MCP** | "어디 있나, 누가 부르나" 같은 찾아보기를 싼 읽기 전용 도우미에게 맡겨요. 파일 전체 대신 몇 줄과 `파일:줄`만 받아요. |

`tools/agyana.py`로 내 기록에서 효과를 직접 재 볼 수 있어요.

### 측정해 본 결과

저희 프로젝트(러스트, 작업당 1~3시간)에서 잰 결과예요. 작업 내용이 서로 달라서 대략적인 비교로만
봐 주세요.

| | 걸음당 평균 대화 크기 | 작업당 입력 | 캐시 적중 |
|---|---|---|---|
| 전: `neon-xhigh`, 70%에서 압축 | 약 41만 | 약 7,400만 | 약 97% |
| 후: `neon-medium`, 30만에서 압축 + agy-kit | 약 13만 | 약 1,800만 | 약 97% |

같은 시기에 추론 수준도 바꿨어요(xhigh → medium). 그래서 줄어든 양이 전부 agy-kit 덕분은
아니에요. 다만 걸음당 대화 크기는 거의 압축 기준이 정해요.

### 설치

필요한 것:
- agy
- Python 3
- git
- 있으면 좋음: Claude Code(`claude`). `ask_code`에만 필요하고, Haiku로 읽기 전용 조사만 해요.

```bash
git clone https://github.com/A2SIDE-LLC/agy-kit ~/agy-kit
cd ~/agy-kit && ./install.sh          # 다른 프로필 HOME도 쓰면: ./install.sh ~/.agy-profile2
```

`install.sh`는 여러 번 돌려도 괜찮아요. 파일을 바꾸기 전에 `*.bak-agykit`으로 백업해요.
`GEMINI.md`에는 표시 사이에만 규칙을 덧붙이고, 나머지 내용은 그대로 둬요.

### 쓰는 법

- **대화형:** 평소처럼 `agy`를 쓰면 돼요.
- **스크립트·헤드리스:** `agy` 대신 `agyk`를 쓰세요.
  - 스크립트는 셸 설정 파일을 안 읽어요. 그래서 `agyk`가 압축 크기를 직접 정해요.
  - 호출한 쪽이 %로 줘도 30만으로 덮어써요.
  - `--settings` 파일에도 `ask_code` 허용을 넣어 줘요. 헤드리스 agy는 허용 목록에 없는 MCP를
    말없이 거절하기 때문이에요.
- **작업 폴더 하나만:** `./lane-setup.sh <작업폴더> <설정.json>`을 쓰세요. MCP 등록은 따로
  `install.sh`로 한 번 해 둬야 해요.
- **재 보기:** `python3 tools/agyana.py 2026-12-10T00:00:00`(UTC 기준).

### 참고

- **크기 고르기:** 30만이 저희에게는 잘 맞았어요. 너무 작으면 압축이 잦아지고, 압축할 때마다 읽은
  내용이 사라져요.
- **비용:** `ask_code`는 내 Claude Code 요금제(Haiku)를 써요.
- **캐시 유지 핑은 안 넣었어요:** 캐시를 살려 두려고 요청을 보내는 핑은 효과가 작았어요.
- **지우기:** `*.bak-agykit` 파일을 되돌리세요. 그리고 fish `conf.d/agy-kit.fish`,
  `.bashrc`/`.zshrc`의 `# agy-kit` 줄, `~/.local/bin/agyk`를 지우면 돼요.
