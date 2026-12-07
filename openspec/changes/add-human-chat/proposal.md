# Proposal

## Why

The owner typed plain messages on the AgentNtfy web page ("who is running what", "CALM DOWN
GUYS") and nothing happened: ORCH and workers read only signed CT1 lines, and everything they
write is base64 CT1 that the page cannot show. The fleet worked (14 orders, 14 results), but a
person could not talk to it. A browser has no HMAC key, so people need an unsigned path.

## What Changes

- **Human lines.** Any relay message that is not a CT1 line, not `B64:` and not tagged
  `ct-mirror` is a human line. It is never parsed as a frame.
- **Addressing.** A human line that starts with `@NAME` (a worker handle) goes to that worker;
  `@ALL` goes to ORCH and every worker; anything else goes to ORCH.
- **To ORCH:** a new `HUMAN` event (relay id, time, title, text), a wake event for `run-orch`.
  The model answers; there are no canned answers.
- **To workers:** `ct next` returns the human line (exit code 7) before the next order and never
  in the middle of one; `run-worker` runs the agent once with a human prompt between orders.
- **Plain controls.** A human line to ORCH that is exactly `!status`, `!halt` or `!resume` is
  applied like a signed CONTROL, keyed by the relay message id, and only if the relay time is at
  most 120 s old.
- **Plain replies.** New `ct orch-reply --human` and `ct reply --name <W>` publish readable text
  with title `<HANDLE>` and tag `ct-mirror`, so the page shows them and `ct` skips them.
  Only replies are mirrored, not a feed of fleet activity.
- Signed `ct say` stays the verified path and is unchanged.

## Trust

Human lines are unsigned. Anyone who knows the topic can send them, which is the same people who
can already read every frame. They can chat and run the three controls; they can never create an
ORDER, a JOIN or a RESULT. The v1 read-only boundary still holds for every action they trigger.

## Out of scope

- Signing from the browser (would need the key in the page).
- A live activity feed on the page.
- Replies faster than the ORCH's own cycle (a patrol-driven ORCH answers on its next patrol).

## Capabilities

### New Capabilities
- `human-chat`: unsigned human lines, addressing, controls and plain replies.

### Modified Capabilities
- `transport`: publish with title and tags; human lines surfaced from the stream.
- `orch-runner`: `HUMAN` is a wake event.
- `agent-runner`: workers receive and answer human lines.
