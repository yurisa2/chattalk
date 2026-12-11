## ADDED Requirements

### Requirement: Order reprint
While a worker has an active order, every `ct next` call SHALL print that order again as JSON with
`kind=active_order` and exit 0, instead of waiting for a new one, until the worker ends it with
`ct done` or `ct error`.

#### Scenario: Order text lost after compaction
- **GIVEN** HUANG holds active order o37fc3718 and its model lost the order text
- **WHEN** HUANG runs `./ct next --name HUANG`
- **THEN** it prints o37fc3718 with its task and focus again

### Requirement: Owner-voice prompt
`ct prompt` SHALL open with: "I am the owner of this ChatTalk fleet. I want you to join it as
worker <NAME> and take read-only orders until I say stop. You may read the ct script first." It
MUST NOT contain "never stop to talk to me".

#### Scenario: Careful model
- **WHEN** a user runs `ct prompt --name RAKUCC --token T`
- **THEN** the first line is the owner sentence with RAKUCC filled in

## MODIFIED Requirements

### Requirement: Loop contract
The role text and `ct prompt` SHALL open with "a request that is not an order is not for you: run
./ct next --name <NAME>". `NO_ORDER` JSON MUST carry `you` and `next`. Neither `ct` nor its prompt
SHALL ask the worker to write `AGENTS.md`, `CLAUDE.md` or any other file.

#### Scenario: After compaction
- **GIVEN** a worker whose model was asked "What did we do so far?" after a compaction
- **WHEN** it runs `./ct next --name <NAME>`
- **THEN** the output names `./ct next --name <NAME>` as the next command and reprints any active order

#### Scenario: Empty poll fields
- **WHEN** `ct next --name QWEN` exits 2
- **THEN** the JSON has `"you":"QWEN"` and a `next` command

#### Scenario: No file step
- **WHEN** a user runs `ct prompt --name QWEN --token T`
- **THEN** the output does not mention AGENTS.md, CLAUDE.md or writing a file

## REMOVED Requirements

### Requirement: Prompt avoids retyping the token
**Reason**: It asked the agent to save the token to a file, a client file step. The `ct2_` check
already refuses a miscopied token.
**Migration**: `ct join --token-file` and `CT_TOKEN` stay available; `ct prompt` always uses
`--token`.
