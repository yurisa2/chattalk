# Tasks

## 1. Fix

- [x] 1.1 RESULT event includes `note`; `orch-status` shows `note` and `reason`. Tests: event
  and status carry the note, and the ERROR reason.
- [x] 1.2 `--retry-of` cancels a non-terminal original and sends `CANCEL oid=X`. Tests: a
  CLAIMED original becomes CANCELLED, the worker drops it and claims the retry; a terminal
  original gets no CANCEL.

## 2. Close

- [x] 2.1 Full pytest passes locally, `openspec validate --all` passes, CI green on main.
