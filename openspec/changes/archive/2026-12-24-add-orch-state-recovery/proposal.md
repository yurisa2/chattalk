# Proposal

## Why

The owner reported: "if the orchestrator falls down, it loses the joins." ORCH keeps the whole
fleet (workers, gens, attempts, cursor, halt epoch) only in `fleet.json`. By default that file sits
under `${XDG_RUNTIME_DIR}/ct-<uid>/<fleet>/ORCH`, which is tmpfs (`/run/user/<uid>`): a reboot wipes
it, and a new ORCH chat on another host never had it. An ORCH with no `fleet.json` knows no worker,
so it ignores their STATUS, ACK and RESULT, refuses orders with `UNKNOWN_WORKER`, and the live
workers stay unknown. A corrupt `fleet.json` is worse: every `ct orch-*` command dies with
`CRASH: JSONDecodeError`. Workers do not help: they re-send HELLO only after a higher lease, and
give up after 5 tries. (Measured against `tests/mock_relay.py`; see design.md.)

## What Changes

- **Durable ORCH state dir:** the default ORCH directory moves from `XDG_RUNTIME_DIR` to
  `${XDG_STATE_HOME:-~/.local/state}/ct-<uid>/<fleet>/ORCH`. An existing ORCH directory in the old
  place is copied once (`config.json`, `fleet.json`); the old one is left alone. No client steps.
- **Safe `fleet.json`:** the existing atomic write gains a rolling `fleet.json.bak` (a copy of the
  last good file, refreshed at most once a minute). A file that does not parse is moved to
  `fleet.json.corrupt` and the backup is used; with no usable backup ORCH starts empty and rebuilds
  from the relay. It never crashes and never starts empty without saying so.
- **Rebuild from the relay:** an ORCH with no roster (`needs_rebuild`) reads the retained frames
  (about 3 h on AgentNtfy), re-learns each worker's name, inst and gen from HELLO, STATUS, ACK,
  RESULT, ERROR and from ORCH's own JOIN_ACK, ORDER and SUPERSEDE frames, the halt epoch and pause
  state, the highest lease, and the open orders. It marks workers live and never makes one start over.
- **Worker re-join:** a new optional body key `orch=<instance>` rides on ORCH frames. A worker that
  sees a different `orch`, or a `JOIN_ACK` with `rehello=1`, sends HELLO again, and keeps trying
  every 5 minutes (no 5-try cutoff) until a JOIN_ACK arrives. ORCH sends `rehello=1` when it gets
  a STATUS, ACK, RESULT or ERROR from a worker it does not know.
- **Gen follows the worker:** a frame with a higher `gen` for the same inst raises ORCH's gen.
- **RECOVERED line:** `ct orch-next` prints one `RECOVERED ...` line (stderr) saying what was
  rebuilt: source, workers, orders.
- Release 1.7.0.

CT1 stays compatible: `orch`, `rehello` are new body keys; 1.5 and 1.6 workers ignore them, and 1.7
ORCH keeps working with them through the rebuild.

## Out of scope

- Moving worker state (`worker_state.json`) to a durable place.
- Orders held on dependencies (`--after`) and ORCH's `retired` marks, events and notes: they exist
  only in `fleet.json`. A rebuild without a backup cannot recover them.
- Orders older than the relay window that no worker still reports (nothing on the relay names them).
- A daemon, tmux, or any file step on the agent side.

## Capabilities

### New Capabilities
- `orch-state-recovery`: safe `fleet.json`, rebuild from the relay, RECOVERED line.

### Modified Capabilities
- `runtime-state`: durable default location for ORCH.
- `worker-liveness`: re-HELLO on a different ORCH, no cutoff.
