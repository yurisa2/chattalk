# orch-state-recovery Specification

## Purpose

Keep ORCH state safe on disk and rebuild the roster and open orders from the relay when it is lost.

## Requirements

### Requirement: Backup and corrupt file
Every `fleet.json` write SHALL also refresh `fleet.json.bak` with the previous good file when the
backup is missing or older than 60 seconds. A `fleet.json` that does not parse SHALL be moved to
`fleet.json.corrupt`; ORCH SHALL load `fleet.json.bak` when it parses, else start empty with
`needs_rebuild` set. In both cases the next `ct orch-next` MUST print a RECOVERED line naming the
source (`backup` or `empty`). No ORCH command SHALL die with a JSON error because of it.

#### Scenario: Corrupt with a good backup
- **GIVEN** `fleet.json` is cut in half and `fleet.json.bak` is a good file with W1 and W2
- **WHEN** `ct orch-next` runs
- **THEN** W1 and W2 are known, `fleet.json.corrupt` holds the broken file, and RECOVERED says
  `source=backup`

#### Scenario: Corrupt with no backup
- **GIVEN** `fleet.json` is cut in half and there is no backup
- **WHEN** `ct orch-next` runs
- **THEN** ORCH rebuilds from the relay and RECOVERED says `source=empty`

### Requirement: Rebuild from the relay
An ORCH whose state has `needs_rebuild` (new directory, deleted file, corrupt file without backup,
or a backup) SHALL, before it serves, read every retained frame and merge into its state, without
replacing anything it already knows:
- per worker name: the inst of its newest frame and not in a SUPERSEDE, and its gen as the highest
  of the gens in that inst's JOIN_ACK, ORDER target_gen, STATUS, ACK, RESULT and ERROR frames (a
  HELLO alone gives the old gen plus 1, or 1); `last_seen` set to now; the worker is `left` when
  its newest STATUS says `left`;
- instances named in a SUPERSEDE as old: retired, so their frames are ignored;
- every ORDER frame as an attempt (same id, DISPATCHED, `dispatched_at` from the frame); the
  normal replay then applies ACK, RESULT and ERROR to it. An order whose target inst is no longer
  the worker's current inst is ORPHANED. A STATUS `working` with an `oid` no ORDER frame explains
  becomes a CLAIMED attempt with task `UNKNOWN`;
- `halt_epoch` as the highest seen on ORCH frames; `paused` when the last halt (CANCEL scope ALL)
  is newer than the last resume; `lease_seen` and, for an ORCH without lease protocol, `lease` as
  the highest lease seen.
After the merge `needs_rebuild` SHALL be cleared. A worker found this way MUST NOT be asked to
start over: its inst and gen are kept.

#### Scenario: Roster lost
- **GIVEN** W1 and W2 joined, W2 holds a claimed order, and `fleet.json` is deleted
- **WHEN** `ct orch-next` runs
- **THEN** W1 and W2 are live with their old inst and gen, W2's order is CLAIMED, and new orders
  to W1 carry the old gen

#### Scenario: Second ORCH on a new host
- **GIVEN** a host with only the token, joined as ORCH, and a fleet with workers on the relay
- **WHEN** `ct orch-next` runs
- **THEN** the workers are known, with no HELLO from them

#### Scenario: Worker with a higher gen than the rebuilt one
- **GIVEN** the relay holds W1's HELLO but no JOIN_ACK, and W1's STATUS says `gen=3`
- **WHEN** ORCH rebuilds
- **THEN** W1 is held at gen 3

#### Scenario: Retired worker frames
- **GIVEN** the relay holds W1 inst A, a SUPERSEDE for A, and W1 inst B
- **WHEN** ORCH rebuilds
- **THEN** W1 is inst B, and A's late frames are ignored

#### Scenario: Relay window expired
- **GIVEN** `fleet.json` is gone and the relay holds no frame of W1
- **WHEN** ORCH rebuilds
- **THEN** W1 stays unknown, and when W1 sends STATUS ORCH asks it to re-join

### Requirement: Open orders survive
Attempts rebuilt from ORDER frames SHALL be healed by `ct orch-next` like any other: re-sent when
unACKed, LOST and re-issued once older than the relay retention window, pooled when the worker is
silent. A RESULT or ERROR read while rebuilding SHALL emit its event with `redelivered=true`.

#### Scenario: Unacked order
- **GIVEN** the relay holds an ORDER to W1 with no ACK, 20 minutes old, and no state
- **WHEN** ORCH rebuilds and runs `ct orch-next`
- **THEN** the order is DISPATCHED and RESENT with the same id

#### Scenario: Order past the window
- **GIVEN** a rebuilt DISPATCHED order whose ORDER frame is older than the retention window
- **WHEN** `ct orch-next` runs its heal pass
- **THEN** it is LOST and re-issued

### Requirement: RECOVERED line
When state was rebuilt, restored from backup, or moved to the durable directory, the next `ct
orch-next` SHALL print once on stderr: `RECOVERED source=<empty|backup|moved> workers=<n> (<names>)
orders=<open> open, <done> finished`. The ORCH chat is expected to tell the owner.

#### Scenario: Printed once
- **GIVEN** a rebuild just happened
- **WHEN** `ct orch-next` runs twice
- **THEN** the first prints the RECOVERED line and the second does not
