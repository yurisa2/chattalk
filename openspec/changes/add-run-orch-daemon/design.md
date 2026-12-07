# Design

## Context

`Orch.poll()` already applies every frame under `state.lock` and `Orch.flush()` publishes
`pending_controls` before dispatches under `publish.lock`. Decision events go to
`fleet.json.events`, which `ct orch-next` pops one at a time. `Worker.run_worker` already shows
the pattern: a Python loop that owns the relay and starts a child per unit of work.
`add-stall-watch` adds attempt timestamps and a one-shot stall check that queues ALERTs.

## Goals / Non-Goals

**Goals:** ORCH answers protocol and OP control with no model; the model runs only for
decisions; a halt or a hung model can never silence the relay.

**Non-Goals:** automatic decisions in the daemon; several daemons per directory.

## Decisions

1. **Loop shape.** `Orch.run_orch(cmd, wake_on, turn_timeout, ack_after, result_after)`:
   `recover()` once, then repeat: `poll(STREAM_CHUNK)` (returns early when a wake event or a
   halt appears), `flush()`, stall check, turn supervision, maybe start a turn. Same polling
   cost as `run-worker`.
2. **Event routing.** After each poll, under `state.lock`, events are moved from `events` into
   `pending_wake` when their type is in `wake_on`; others are appended to
   `$CT_HOME/events.log` and dropped. `ct orch-next` keeps working when no daemon runs; with a
   daemon it sees nothing, and the prompt says to use `CT_EVENTS_JSON` instead.
3. **Starting a turn.** Only when `orch_turn` is empty, `paused` is false and `pending_wake` is
   non-empty. In one `state.lock` write: `orch_turn = {pgid: null, events, epoch, started}`,
   `pending_wake = []`. Then spawn with `start_new_session=True`, stdout and stderr to the run
   file, and record `pgid`. `CT_PROMPT` is the orchestrator role text plus a summary of the
   events; `CT_BIN` is the absolute path of the running `ct`, so the model calls the same file.
4. **Supervision.** Each cycle: child exited -> clear `orch_turn`. `halt_epoch` above
   `orch_turn.epoch`, or `now - started > turn_timeout` -> `killpg(SIGKILL)`, reap, put the turn's
   events back at the front of `pending_wake`, clear `orch_turn`, and log the reason.
5. **Child commands.** The model calls `$CT_BIN orch-order`, `orch-reply`, `orch-status`. They
   take `state.lock` and `publish.lock` like any other `ct` process, so they serialize with the
   daemon. No new IPC.
6. **Single instance.** The daemon holds a non-blocking `flock` on `$CT_HOME/orch.lock` for its
   lifetime; failing to get it exits 6 with a clear message.
7. **Restart.** If `orch_turn` exists at start, kill its `pgid` if alive (ignore
   `ProcessLookupError`), mark each event `redelivered: true`, and requeue them. Chosen over
   dropping them: a lost RESULT is worse than a repeated look, and the prompt tells the model
   to check `orch-status` before acting on a redelivered event.
8. **CLI.** `ct run-orch` takes `--cmd` or `--agent` (the `AGENTS` presets),
   `--turn-timeout 300`, `--wake-on` (comma list), and `--ack-after` / `--result-after`
   passed to the stall check.

## Risks / Trade-offs

- A model that ignores `CT_EVENTS_JSON` and calls `orch-next` gets nothing: covered by the prompt.
- Killing a turn mid-`orch-order` is safe: `create_order` is one locked write, so the order
  either exists or not.
- A slow model delays decisions but never protocol replies.

## Multi-user decisions

9. **Runtime path.** `${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>`. The uid level stops
   users from colliding in a shared `/tmp`; the fleet level (hash of server + topic, not the
   key) stops two fleets of one user from sharing `fleet.json`. `XDG_RUNTIME_DIR` is already
   per user and `0700` where it exists. *Alternative:* `~/.local/state/ct`; rejected because
   state should not outlive a reboot by default and home may be on slow network storage.
10. **Back compatibility.** `CT_HOME` still wins. A legacy `/tmp/ct-<HANDLE>` is used only if
    no new-style directory exists and it passes the owner, mode and symlink checks. `join`
    always creates the new style.
11. **Shared file.** `bin/ct` never writes next to itself. `Transport` writes `bearer.hdr`
    into the runtime directory only (today it can fall back to `/tmp`). `CT_BIN` is
    `os.path.realpath(sys.argv[0])`. Install line: download to `ct.tmp.$$` in the target
    directory, `chmod +x`, then `mv -f` (atomic on one filesystem).
12. **Out of scope: two ORCHs on one token.** Two ORCH processes on different users or
    machines would both answer HELLO. Docs say "one ORCH per token"; a wire-level lease is a
    later change.
