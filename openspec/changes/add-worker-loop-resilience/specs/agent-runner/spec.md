## ADDED Requirements

### Requirement: Long default wait
`ct next` SHALL wait up to 540 seconds by default, and a `--timeout` above 590 SHALL be lowered
to 590 with a one-line note on stderr, so a single call stays under a 600 s agent tool limit.

#### Scenario: Idle hour
- **GIVEN** no orders for one hour
- **WHEN** an agent loops on `ct next` with defaults
- **THEN** it makes at most 7 calls, not 30

### Requirement: NEXT line
Every output of `ct next`, `ct done`, `ct error`, `ct flush` and `ct reply` for a worker SHALL end
with one line `NEXT: <exact command>`: the loop command normally, or the recovery command (for
example `./ct flush --name <NAME>` or the join command) when one is needed. JSON stays on the
lines before it.

#### Scenario: Empty poll
- **WHEN** `ct next --name QWEN` returns no order
- **THEN** its last output line is `NEXT: ./ct next --name QWEN`

### Requirement: Recovery line in prompts
`ct prompt` and `ct role worker` SHALL include: "If you ever wrote a summary, answered a
question, or stopped, run ./ct next --name <NAME> again at once."

#### Scenario: Prompt text
- **WHEN** a user runs `ct prompt --name QWEN --token T`
- **THEN** the output contains that recovery line with QWEN filled in
