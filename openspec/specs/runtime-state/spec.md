# runtime-state Specification

## Purpose

Keeps each party's state safe on local disk across crashes and concurrent commands.

## Requirements

### Requirement: Runtime directory checks
The runtime directory SHALL be `/tmp/ct-<HANDLE>` unless `CT_HOME` is set. `ct` MUST refuse a
directory that is a symlink, not owned by `os.getuid()`, or not mode `0700`, and a
`config.json` that is not a `0600` regular file owned by the user.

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
