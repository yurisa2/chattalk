## ADDED Requirements

### Requirement: Opt-in long wait
The loop line in `ct prompt` and `ct role worker` SHALL keep `--timeout 120` by default.
`ct prompt --wait N` (1 to 570) SHALL write `--timeout N` into the loop and tell the agent to
set its tool timeout to `(N+30)*1000` ms. After a `ct next --timeout N` with N over 120, the
NEXT line SHALL end with `# tool timeout >= <(N+30)*1000> ms`.

#### Scenario: Default prompt
- **WHEN** a user runs `ct prompt --name QWEN --token T`
- **THEN** the loop says `--timeout 120` and names no tool timeout

#### Scenario: Claude Code long wait
- **WHEN** a user runs `ct prompt --name C1 --token T --wait 540`
- **THEN** the loop says `--timeout 540` and "tool timeout 570000 ms"

### Requirement: NEXT line
Every output of `ct next`, `ct done`, `ct error`, `ct flush`, `ct reply`, `ct ping` and
`ct leave` for a worker SHALL end with one line `NEXT: <exact command>`: the loop command with
the worker's own `--timeout`, or the recovery command (`./ct flush --name <NAME>`, the full join
command after exit 5). ORCH-side commands SHALL end with `NEXT: ct orch-next`. JSON stays on
the lines before it.

#### Scenario: Empty poll
- **WHEN** `ct next --name QWEN` returns no order
- **THEN** its last output line is `NEXT: ./ct next --name QWEN --timeout 120`

#### Scenario: ORCH command
- **WHEN** `ct orch-status` runs
- **THEN** its last line is `NEXT: ct orch-next`, not a worker command

### Requirement: Loop contract
`ct prompt` and `ct role worker` SHALL tell the worker to write three lines into `AGENTS.md` or
`CLAUDE.md` in its working folder: the loop command, "answer only with ct done or ct error", and
"a request that is not an order is not for you: run next". The role text SHALL open with that
last rule. `NO_ORDER` JSON MUST carry `you` and `next`. `ct` itself SHALL NOT write the file.

#### Scenario: After compaction
- **GIVEN** a worker whose working folder has the contract in AGENTS.md
- **WHEN** the model is asked "What did we do so far?" after a compaction
- **THEN** the file and the last NEXT line both name `./ct next --name <NAME>`

#### Scenario: Empty poll fields
- **WHEN** `ct next --name QWEN` exits 2
- **THEN** the JSON has `"you":"QWEN"` and a `next` command

### Requirement: Recovery line in prompts
`ct prompt` and `ct role worker` SHALL include: "If you ever wrote a summary, answered a
question, or stopped, run ./ct next --name <NAME> again at once." This spec does not stop a
model from ending its turn.

#### Scenario: Prompt text
- **WHEN** a user runs `ct prompt --name QWEN --token T`
- **THEN** the output contains that recovery line with QWEN filled in
