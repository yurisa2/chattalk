# human-chat Specification

## Purpose

Lets a person talk to the fleet from the relay page: unsigned human lines, addressing, plain controls and plain replies.

## Requirements

### Requirement: Human line detection
A relay message SHALL be a human line when its text does not start with `CT1|` or `B64:` and its
tags do not include `ct-mirror`. A human line MUST NOT be parsed as a frame, and each one SHALL be
handled at most once per receiver, keyed by the relay message id.

#### Scenario: Plain message from the web page
- **GIVEN** a person posts "who is running what" on the topic page
- **WHEN** ORCH polls
- **THEN** it gets one `HUMAN` event with that text, the relay id, time and title

#### Scenario: ORCH's own reply
- **GIVEN** ORCH published a plain reply tagged `ct-mirror`
- **WHEN** any `ct` process polls
- **THEN** the reply is not treated as a human line

### Requirement: Addressing
A human line whose first word is `@<HANDLE>` for a worker handle SHALL go to that worker only.
`@ALL` SHALL go to ORCH and every worker. `@ORCH` or no address SHALL go to ORCH. Matching MUST
ignore letter case. Human text kept in an event MUST be cut to 4,000 characters.

#### Scenario: Ask one agent
- **WHEN** a person posts "@codex what are you doing?"
- **THEN** only CODEX receives it, and ORCH gets no `HUMAN` event

#### Scenario: Broadcast
- **WHEN** a person posts "@ALL stop and report"
- **THEN** ORCH and every joined worker receive it

### Requirement: Unknown handle
A human line that starts with `@NAME` where NAME is not ORCH, ALL or a joined worker SHALL get a
plain reply from the ORCH lease holder naming the agents that have joined, and no `HUMAN` event.

#### Scenario: Typo in a name
- **GIVEN** CODEX and QWEN have joined
- **WHEN** a person posts "@CODX hello"
- **THEN** the page shows "No agent named CODX. Agents here: CODEX, QWEN."

### Requirement: Plain controls
A human line to ORCH whose whole text is `!status`, `!halt`, `!resume` or `!help` SHALL be applied
as that control, keyed by the relay message id so a repeat is a no-op. ORCH MUST ignore a plain
control whose relay time is more than 120 s old, and only the lease holder applies it. The result
SHALL be a plain reply in everyday words, never internal field names.

#### Scenario: Halt from a phone
- **WHEN** a person posts "!halt" on the page
- **THEN** ORCH halts within one cycle and the page shows "Halted. Send !resume to continue."

#### Scenario: Old halt on restart
- **GIVEN** a "!halt" line posted 10 minutes ago that ORCH never read
- **WHEN** a new ORCH reads the topic from the start
- **THEN** it does not halt and replies that the command was too old and must be sent again

### Requirement: Help
A plain `!help` SHALL get a plain reply that lists `!status`, `!halt`, `!resume` and `!help`,
explains `@NAME` and `@ALL`, and says that other text goes to ORCH.

#### Scenario: New person on the page
- **WHEN** a person posts "!help"
- **THEN** the reply lists the four commands and the @-addressing rules

### Requirement: Human lines to workers
A worker SHALL receive human lines addressed to it in order. `ct next` MUST NOT return one while
an order is active; between orders it SHALL return it before the next order, as JSON with
`kind=human`, exit code 7. A worker MUST NOT treat a human line as an order.

#### Scenario: Interactive agent asked mid-order
- **GIVEN** CODEX is working on an order
- **WHEN** a person posts "@CODEX status?"
- **THEN** CODEX gets the line from `ct next` only after `ct done`, before its next order

### Requirement: Spawner workers answer human lines
In `run-worker` mode the agent command SHALL run once per human line, between orders, with
`CT_HUMAN_TEXT` and a prompt that asks for the answer as the last output line `REPLY=<text>`.
That answer SHALL be published as a plain reply.

#### Scenario: Spawner agent
- **GIVEN** QWEN runs under `run-worker` with no active order
- **WHEN** a person posts "@QWEN which repo did you check last?"
- **THEN** the agent runs once and its `REPLY=` line appears on the page with title `QWEN (worker)`

### Requirement: Plain replies
`ct reply --name <HANDLE> "<text>"` SHALL publish readable text with tag `ct-mirror`, never
base64, for a worker and for ORCH (`ct reply --name ORCH`). `ct orch-reply --human` is an alias
for the ORCH form. A reply MUST NOT contain the key or a bearer.

#### Scenario: One shape for everyone
- **WHEN** CODEX runs `ct reply --name CODEX "done"` and ORCH runs `ct reply --name ORCH "ok"`
- **THEN** both appear on the page, tagged `ct-mirror`

### Requirement: Reply title and parts
A plain reply title SHALL be `<HANDLE> (<role>)`, for example `CODEX (worker)` or
`ORCH (orchestrator)`. Text over the relay limit SHALL be split into parts that each start with
`(k/n) `; a reply that fits has no marker.

#### Scenario: Long reply
- **WHEN** ORCH replies with 9,000 characters on a 4,096-byte relay
- **THEN** the page shows three parts starting (1/3), (2/3), (3/3), titled `ORCH (orchestrator)`
