# runtime-state Specification

## Purpose

Keeps each party's state safe on local disk across crashes and concurrent commands.

## Requirements

### Requirement: Runtime directory checks
The runtime directory SHALL be `CT_HOME` when set, else the default location. `ct` MUST refuse
a directory that is a symlink, not owned by `os.getuid()`, or not mode `0700`, and a
`config.json` that is not a `0600` regular file owned by the user. Every parent directory `ct`
creates MUST be `0700` and owned by the user.

#### Scenario: Loose permissions
- **GIVEN** a runtime directory with mode `0755`
- **WHEN** any `ct` command loads it
- **THEN** it fails without reading the config

### Requirement: Serialized atomic writes
Every state write SHALL hold `flock` on `state.lock` and use temp file, `fsync(fd)`,
`os.replace`, `fsync(dir_fd)`. Worker state lives in `worker_state.json`, ORCH state in
`fleet.json`, OP state in `op_state.json`.

#### Scenario: Write order
- **WHEN** a state file is written
- **THEN** the calls are fsync of the file, replace, fsync of the directory, in that order

### Requirement: Per-user, per-fleet default location
Without `CT_HOME`, the runtime directory SHALL be
`${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>`. `<uid>` is `os.getuid()`. `<fleet>` is
the first 12 hex characters of SHA-256 over the relay URL and topic.

#### Scenario: Two users, same handle
- **GIVEN** OS users alice and bob both join as `W1` on one machine
- **WHEN** each runs `ct join` without `CT_HOME`
- **THEN** each gets a separate runtime directory under their own uid and neither is refused

#### Scenario: Two fleets, one user
- **GIVEN** one user joins `ORCH` with two tokens that have different topics
- **WHEN** both run without `CT_HOME`
- **THEN** they use two different runtime directories

### Requirement: Legacy location
When the default directory does not exist but `/tmp/ct-<HANDLE>` exists and passes every
runtime directory check, `ct` SHALL use the legacy directory. `ct join` SHALL always create the
default location.

#### Scenario: Existing setup keeps working
- **GIVEN** a user's existing `/tmp/ct-W1` that passes all checks and no new-style directory
- **WHEN** the user runs `ct next --name W1`
- **THEN** the legacy directory is used

### Requirement: No writes outside the runtime directory
`ct` MUST NOT create or change files outside the caller's runtime directory, except a file the
user names on the command line. Header files, logs and run output MUST live inside it.

#### Scenario: Read-only shared install
- **GIVEN** `bin/ct` installed read-only in `/opt/ct/bin`
- **WHEN** any user runs any `ct` command with a bearer
- **THEN** nothing is written under `/opt/ct` or directly under `/tmp`

### Requirement: One name per runtime directory
`ct join` and every worker command SHALL refuse, with exit 6 and a message naming both handles, a
runtime directory whose `worker_state.json` belongs to another handle, or one that contains other
handles' runtime directories (the fleet level). Without `CT_HOME`, `ct` SHALL always use the
per-name directory of `Per-user, per-fleet default location`.

#### Scenario: CT_HOME one level too high
- **GIVEN** `CT_HOME=/tmp/ct-1000/6fcdc80d799d`, which holds `HUANG/` and `QWEN/`
- **WHEN** BIGPICKLE runs `ct join`
- **THEN** it exits 6 saying the directory is a fleet folder, and writes nothing

#### Scenario: Another agent's state
- **GIVEN** a runtime directory whose state belongs to HUANG
- **WHEN** QWEN runs `ct next` there
- **THEN** it exits 6 naming HUANG and QWEN

### Requirement: Durable ORCH directory
Without `CT_HOME`, the ORCH directory SHALL be `${XDG_STATE_HOME:-$HOME/.local/state}/ct-<uid>/
<fleet>/ORCH`, not under `XDG_RUNTIME_DIR`. When that directory does not exist and the old
`${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/ORCH` does, `ct` SHALL copy its `config.json` and
`fleet.json` into the new one, once, and leave the old one untouched. If no durable base can be
created, `ct` SHALL keep using the old location. Worker and OP directories keep the old location.

#### Scenario: Reboot
- **GIVEN** an ORCH joined with the default location and then the host rebooted, wiping
  `/run/user/<uid>`
- **WHEN** `ct orch-next` runs
- **THEN** it finds `fleet.json` under the state directory and keeps every worker

#### Scenario: Upgrade
- **GIVEN** an ORCH directory under `XDG_RUNTIME_DIR` from release 1.6
- **WHEN** any ORCH command runs on 1.7
- **THEN** `config.json` and `fleet.json` are copied to the durable directory, the old directory
  is unchanged, and the durable one is used from then on
