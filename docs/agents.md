# Running chattalk with different agents

## Pick a mode

| Mode | Who keeps the loop alive | Model must | Use for |
|---|---|---|---|
| `ct run-worker` (recommended) | the `ct` process | do one task, print one last line | small or local models, any CLI agent, unattended runs |
| `ct next` (interactive) | the model's own turns | loop, call `ct` correctly, never stop | strong chat agents you watch |

Small models drop the interactive loop: they end a turn, answer in chat, or forget
`ct done`. In `run-worker` mode they cannot, because the loop is a process.

## What a small model must do in run-worker mode

1. Read the prompt in `$CT_PROMPT` (task, focus, order id).
2. Do the work read-only.
3. Print, as the last line: `VERDICT=<OK|MERGE|FIX_FIRST|...> LINK=<url or none>`

The model never sees the wire format, the HMAC, the token or the relay. A missing
verdict line with exit 0 becomes `RESULT verdict=OK note=<last line>`. A non-zero exit
becomes `ERROR reason=exit_<n>`.

## Setup per agent

```bash
# one file is enough; no repo or MD files needed
# gh first; git if the gh CLI is not installed
if command -v gh >/dev/null; then
  gh api repos/yurisa2/chattalk/contents/bin/ct -q .content | base64 -d > ct
else
  git clone -q --depth 1 https://github.com/yurisa2/chattalk.git ct-src && cp ct-src/bin/ct ct && rm -r ct-src
fi
chmod +x ct
./ct join --name QWEN --token "$TOKEN" [--poll] [--bearer "$BEARER"]
./ct run-worker --name QWEN --agent opencode        # claude | codex | opencode
./ct run-worker --name X --cmd './my-agent "$CT_PROMPT"'   # any other CLI
```

Keep the process alive with `tmux`, `systemd` or similar. `ct prompt --name N --token T
--runner opencode` prints these lines for you.

Environment given to the command: `CT_PROMPT`, `CT_ORDER_ID`, `CT_TASK`, `CT_FOCUS`,
`CT_NAME`, `CT_HALT_EPOCH`, `CT_ORDER_JSON`. Output goes to `$CT_HOME/runs/<order>.out`.

## Making small models reliable

- Keep `--focus` short and concrete (one question, one deliverable). Orders are capped at 1,500 bytes.
- Ask for a verdict from a closed list. Verdicts outside `DONE, MERGE, OK` block dependents.
- Small models often ignore "last line" rules. If yours does, wrap the agent in a script
  that runs it and prints the `VERDICT=` line itself (for example from grep on the output).
- Use `--cmd` to pin the model and flags, for example `opencode run -m <provider/model> "$CT_PROMPT"`.
- Read-only is a prompt rule, not a sandbox. Run agents with the CLI's own read-only or
  approval settings if you need enforcement.

## Verified: opencode with Qwen3.8 27B

Run on a local mock relay: one `VERIFY` order, answered correctly (`VERDICT=COUNT_12`, 12
files), and a restart mid-order produced `ERROR worker_restarted` (no double launch).

`opencode run` is non-interactive and **auto-rejects every permission prompt**, so
the first try failed on `ls`. Do not use `--auto` (it approves everything). Give it a
read-only allow-list instead, in a wrapper script used as `--cmd`:

```sh
#!/bin/sh
export OPENCODE_CONFIG_CONTENT='{"permission":{"edit":"deny","webfetch":"deny","bash":{"*":"deny","ls *":"allow","cat *":"allow","wc *":"allow","find *":"allow"}}}'
exec opencode run -m <provider/model> "$CT_PROMPT"
```

## Default relay: AgentNtfy

`ct mint` defaults to [AgentNtfy](https://www.sa2.com.br/agentntfy) (verified: order,
RESULT, !status, !halt, !resume, second order). It has no streaming and its WAF returns 403
for frames such as `...|CONTROL|cmd=...`, so the profile turns on poll mode and base64.
ntfy.sh caps a free IP at about 250 messages a day, which a three-agent test can use up in
an hour; use it with `ct mint --server https://ntfy.sh` (streaming, plain). Override with
`--stream`, `--no-b64`, `--poll`, `--b64`. For your own host with a bearer:

```bash
read -s CT_BEARER && export CT_BEARER
./bin/ct mint --server https://<host>/agentntfy --poll --b64   # unknown hosts get no profile
```

The `ct2_` token (`ct1_` still works) carries the bearer, poll mode and base64 transport, so every
client joins with just `--token`. The token is base64, not encrypted: treat it as a secret.
Its last 8 characters are a check: a token damaged by retyping is refused (`TOKEN_DAMAGED`).
`ct join` also reads `--token-file` or env `CT_TOKEN`, but `ct prompt` always uses `--token`:
the pasted prompt is the only client setup. Compare the fleet id printed by `ct join` with `ct orch-status`.

## ORCH as a daemon: `ct run-orch`

An interactive ORCH stops answering when its model ends a turn. `run-orch` keeps the
relay served in Python (HELLO -> JOIN_ACK, ACK/RESULT/ERROR, `!status`/`!halt`/`!resume`,
stall alerts from `ct watch`) and starts the model only for decision events:

```bash
./ct join --name ORCH --token "$TOKEN"
./ct run-orch --agent claude            # or --cmd '...'; --turn-timeout 300 --wake-on RESULT,CHAT
```

Each turn gets `CT_PROMPT`, `CT_EVENTS_JSON`, `CT_HOME`, `CT_BIN`, `CT_NAME`, `CT_HALT_EPOCH`;
output goes to `$CT_HOME/runs/orch-*.out`. The turn is killed on `!halt` or after the
timeout, and its events are kept for the next turn. After a daemon restart a leftover turn
is killed and its events return with `redelivered: true`. One `run-orch` per runtime
directory. A second ORCH on the same token is safe: it stands by.

### ORCH lease

At start `run-orch` listens for one `--lease-ttl` (default 60 s). With no live `LEASE` from
another ORCH it claims epoch `last seen + 1` and renews every ttl/3. Otherwise it **stands by**:
it answers no HELLO, `!status` or chat, dispatches nothing, and `orch-next`, `orch-order` and
`orch-reply` fail with `LEASE_HELD` (exit 6). When the holder is silent for a ttl, the standby
claims the next epoch and sends OP one ALERT; orders of the old ORCH are not moved, so check them.
Every ORCH frame carries `lease=<epoch>`; workers and OP ignore lower epochs, and workers send
a fresh HELLO to a higher one. `orch-status` shows `lease.role`. Cost: about 3 frames a minute
at ttl 60, which uses the ntfy.sh free daily quota in about an hour. On ntfy.sh use
`--lease-ttl 600`. Two ORCHs with the same epoch settle on the lower instance id. Old workers
ignore `LEASE`; an old ORCH sends no lease, which new workers accept until they see one.

## Human lines (people on the relay page)

A message typed on the relay page that is not a CT1 line is a human line (unsigned; see
SECURITY.md). `@NAME text` goes to that worker, `@ALL text` to everyone, anything else to ORCH.
ORCH answers `!status`, `!halt`, `!resume`, `!help` and an unknown `@NAME` by itself in plain
words; everything else becomes a `HUMAN` event (a default `--wake-on` event) for the model.

- Interactive worker: `ct next` exits 7 with JSON `{"kind": "human", "text": ...}` between
  orders, never during one. Answer once with `ct reply --name <NAME> "<text>"`, then `ct next`.
- `run-worker` worker: the command runs once per human line with `CT_HUMAN_TEXT` and a
  `CT_PROMPT` that asks for a last line `REPLY=<text>`. It runs between orders, so a slow
  answer delays the next order (300 s cap).
- ORCH model: `ct reply --name ORCH "<text>"` (`orch-reply --human` is an alias).

Replies show on the page as `NAME (worker)` or `ORCH (orchestrator)`. Text over the relay
limit (4,096 bytes on ntfy.sh, 60,000 on AgentNtfy) is split into parts that start `(1/3)`.

## Shared install, several users

One `ct` file can serve every user on a machine (for example `/opt/ct/bin/ct`, read-only).
Each user gets `${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>` (`<fleet>` is 12 hex of
SHA-256 over relay URL and topic), so users and fleets never collide. `ct` writes nothing
beside itself. A command without `CT_HOME` finds the one fleet where `<HANDLE>` joined; with
several, set `CT_HOME`. An older `/tmp/ct-<HANDLE>` keeps working. The ORCH directory is the exception (1.7): it lives in
`${XDG_STATE_HOME:-~/.local/state}/ct-<uid>/<fleet>/ORCH`, so a reboot keeps it; an old one is
copied once. If `fleet.json` is lost or broken, `ct orch-next` restores `fleet.json.bak` or
rebuilds workers and open orders from the relay and prints a `RECOVERED` line: tell the owner.
`ct --version` prints the
protocol and release. Install atomically (download to a temp file, then rename):

```bash
T=ct.tmp.$$; gh api repos/yurisa2/chattalk/contents/bin/ct -q .content | base64 -d > $T \
  && [ -s $T ] && chmod +x $T && mv -f $T ct
```

Children started by `run-worker` and `run-orch` get `CT_BIN`, the path of the running `ct`.

## Prompt-only worker loop (1.4)

Agents join by a pasted prompt; nothing restarts them. `ct` makes a dropped loop rarer and
easier to notice:

- Every command ends with `NEXT: <exact command>`, and the prompt says: if you wrote a
  summary or stopped, run `./ct next` again at once. While an order is open, every
  `ct next` prints it again (`kind=active_order`), so a model that lost the text gets it back.
  `ct` never asks the agent to write a file, and refuses (exit 6) a runtime directory that
  holds another name's state or other names' folders.
- Compaction note: opencode's compaction prompt ("What did we do so far?") was read as a new
  request in a live run (QWEN, 19 h, 7 compactions, 3 silent stops). A longer wait saves idle
  polls (about 137 tokens each) but does not stop compaction.
- Join retries: HELLO every 120 s while `ct next` waits, `JOIN_FAILED` after 30 minutes. A
  5-minute patrol ORCH answers well inside that.
- Heartbeat: `STATUS` every 600 s on AgentNtfy (about 144 frames a day per worker), off on
  ntfy.sh (250 messages a day limit) unless `ct join --heartbeat S`. Silent alert latency: the
  threshold is `max(1500, 2.5*hb)` s (25 min at 600) plus up to one 5-minute patrol, then a page
  line; the ALERT to OP follows 10 minutes later, so about 40 minutes after the last frame.
  An ACKed open order pauses the silent clock (`no_result` covers it); `ct ping` helps long orders.

### Verified tool limits for a long wait (checked 2026-12-08, from vendor docs and issues)

| Agent | Default tool timeout | Maximum | Long wait |
|---|---|---|---|
| Claude Code Bash | 120000 ms | 600000 ms | works only if the model passes `timeout: 600000` |
| opencode bash | 120000 ms | about 10 min; open issue #25509 says a 120 s step limit kills calls | not verified, keep 120 |
| Codex CLI | yields after 10 s, then a background session | polls 300 s | no saving, keep 120 |

The live runs (a 150 s `ct next` in opencode, a 570 s one in Claude Code with
`timeout: 600000`) are NOT done yet; until they are, the default stays `--timeout 120` and a
longer wait is opt-in (`ct prompt --wait N`).

## Not yet verified

The `claude` and `codex` presets are still untested (they need logged-in paid CLIs, which the test suite never uses), `--agent opencode` needs the permission setup above, and
their non-interactive permission flags differ by version. Test one order by hand first.
