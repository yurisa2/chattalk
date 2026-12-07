# Proposal

## Why

Workers keep their loop in Python with `ct run-worker`, but ORCH still depends on an
interactive LLM polling `ct orch-next`. When that LLM ends a turn, runs out of context or
waits on a prompt, `HELLO` goes unanswered, OP's `!status` / `!halt` / `!resume` stall at
`RELAY_ACCEPTED`, and the fleet looks dead. Protocol work needs no model; only decisions do.

## What Changes

- New command `ct run-orch --cmd C | --agent claude|codex|opencode [--turn-timeout S]
  [--wake-on T1,T2,...] [--ack-after S] [--result-after S]`:
  - keeps ORCH on the relay 24/7 in Python: `HELLO` -> `JOIN_ACK`, ACK/RESULT/ERROR
    bookkeeping, dependency release, `!status` / `!halt` / `!resume` answered at once
    (`ORCH_CONFIRMED`) with zero model tokens;
  - runs the stall check from `add-stall-watch` on every cycle, so `no_ack` and `no_result`
    stalls raise an `ALERT` to OP and a `STALLED` event without a model;
  - starts the orchestrator CLI only for decision events (default `wake_on`: `CHAT`,
    `RESULT`, `ERROR`, `ORPHANED`, `BLOCKED_DEPENDENCY`, `WORKER_JOINED`, `STALLED`), batching
    all pending ones into one turn;
  - each turn gets `CT_PROMPT`, `CT_EVENTS_JSON`, `CT_HOME`, `CT_BIN`, `CT_NAME`,
    `CT_HALT_EPOCH`; output goes to `$CT_HOME/runs/orch-<ts>-<rand>.out`;
  - keeps polling while a turn runs; kills the turn's process group on `!halt` or after
    `--turn-timeout` (default 300 s); starts no turn while paused.
- `fleet.json` gains `orch_turn` (running turn: pgid, events, epoch, started) and
  `pending_wake` (events waiting for the next turn).
- The built-in `ct role orch` text and `docs/agents.md` describe daemon mode.
- No new frame types and no wire-format change. Workers are unchanged.

## Depends on

`add-stall-watch` (attempt timestamps and the `STALLED` event). Apply it first.

## Out of scope

- The daemon acting on decisions itself (ORCH still proposes, OP decides).
- Running more than one `run-orch` per runtime directory (the second one exits).
- Streaming partial LLM output to OP.

## Capabilities

### New Capabilities
- `orch-runner`: the ORCH daemon, its wake rules and turn control.

### Modified Capabilities
- none (it reuses `attempts`, `halt-resume` and `stall-watch` as specified)
