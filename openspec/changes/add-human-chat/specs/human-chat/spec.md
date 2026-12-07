## ADDED Requirements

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

### Requirement: Plain controls
A human line to ORCH whose whole text is `!status`, `!halt` or `!resume` SHALL be applied as the
matching control, with the relay message id as its id, so a repeat is idempotent. ORCH MUST
ignore a plain control whose relay time is more than 120 s old, and only the lease holder
applies it. The result SHALL be posted as a plain reply.

#### Scenario: Halt from a phone
- **WHEN** a person posts "!halt" on the page
- **THEN** ORCH halts within one ORCH cycle and a plain reply "halted halt_epoch=N" appears on the page

#### Scenario: Old halt on restart
- **GIVEN** a "!halt" line posted 10 minutes ago that ORCH never read
- **WHEN** a new ORCH reads the topic from the start
- **THEN** it does not halt and posts a plain reply that the control was too old

### Requirement: Human lines to workers
A worker SHALL receive human lines addressed to it in order. `ct next` MUST NOT return one while
an order is active; between orders it SHALL return it before the next order, as JSON with
`kind=human`, exit code 7. In `run-worker` mode the agent command SHALL run once per human line,
between orders, with `CT_HUMAN_TEXT` and a prompt that asks for the answer as the last output
line `REPLY=<text>`; that answer is published as a plain reply. A worker MUST NOT treat a human
line as an order.

#### Scenario: Interactive agent asked mid-order
- **GIVEN** CODEX is working on an order
- **WHEN** a person posts "@CODEX status?"
- **THEN** CODEX gets the line from `ct next` only after `ct done`, before its next order

#### Scenario: Spawner agent
- **GIVEN** QWEN runs under `run-worker` with no active order
- **WHEN** a person posts "@QWEN which repo did you check last?"
- **THEN** the agent runs once and its `REPLY=` line appears on the page with title `QWEN`

### Requirement: Plain replies
`ct orch-reply --human "<text>"` and `ct reply --name <HANDLE> "<text>"` SHALL publish readable
text with title `<HANDLE>` and tag `ct-mirror`, never base64. Text over the relay's limit SHALL be
split into parts marked `(k/n)`. A reply MUST NOT contain the token, the key or a bearer.

#### Scenario: Long reply
- **WHEN** ORCH replies with 9,000 characters on a 4,096-byte relay
- **THEN** the page shows three parts marked (1/3), (2/3), (3/3)
