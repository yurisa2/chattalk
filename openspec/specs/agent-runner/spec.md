# agent-runner Specification

## Purpose

Lets any agent CLI work as a worker without keeping a loop alive in its own turns.

## Requirements

### Requirement: Built-in roles and prompts
`ct role worker|orch` SHALL print the role rules, so a client needs no repo or Markdown files.
`ct prompt --name N --token T [--runner R]` SHALL print a ready worker prompt or shell setup
whose download step uses `gh` and falls back to `git clone` when `gh` is missing.

#### Scenario: No gh on the machine
- **GIVEN** a machine without the `gh` CLI
- **WHEN** the printed download line runs
- **THEN** it gets `bin/ct` with `git clone`

### Requirement: Process-held loop
`ct run-worker --name N --cmd C` (or `--agent claude|codex|opencode`) SHALL poll forever and
start C once per order with `CT_PROMPT`, `CT_ORDER_ID`, `CT_TASK`, `CT_FOCUS`, `CT_NAME`,
`CT_HALT_EPOCH` and `CT_ORDER_JSON` set. A last output line `VERDICT=<V> LINK=<url>` becomes the
RESULT; exit 0 without it becomes `RESULT verdict=OK`; a non-zero exit becomes `ERROR`.

#### Scenario: Any CLI
- **GIVEN** `--cmd './my-agent "$CT_PROMPT"'`
- **WHEN** an ORDER arrives and the agent prints `VERDICT=MERGE LINK=http://x/1`
- **THEN** ORCH receives `RESULT verdict=MERGE`

### Requirement: Shared install
`ct --version` SHALL print the CT1 protocol version and the file's release version. The install
line that `ct prompt` prints and the docs show SHALL download to a temp file in the target
directory and rename it into place only after the download succeeds, so concurrent users never
run a partial file. Child processes started by `run-worker` and `run-orch` SHALL get `CT_BIN`,
the absolute path of the running `ct`, so every user calls the same shared file.

#### Scenario: Two users install at once
- **GIVEN** two users run the install line into the same shared directory at the same time
- **WHEN** both finish
- **THEN** the file is complete and runs, and neither saw a partial file

#### Scenario: Version check
- **WHEN** a user runs `ct --version`
- **THEN** it prints the protocol version `CT1` and the release version
