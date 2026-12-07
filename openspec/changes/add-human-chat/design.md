# Design

## Context

Seen live on 2026-12-07 on AgentNtfy: two plain web-page messages were dropped while 14 signed
orders and results flowed. AgentNtfy and ntfy.sh both return `id`, `time`, `title` and `tags` per
message (checked live with `Tags: ct-mirror`). Workers already ignore non-CT1 lines, so the change
is additive.

## Decisions

1. **Detection by shape and tag, not text.** Human = not `CT1|`, not `B64:`, no `ct-mirror` tag.
   ORCH and worker replies carry `ct-mirror`, so no echo loops and no text parsing.
2. **Transport yields metadata.** `stream()` yields `(id, message, meta)` with `time`, `title`,
   `tags`; the poll loop routes human lines to a new `handle_human(st, msg)` per node type.
   Seen relay ids for human lines are kept in `seen_ids` (same pruning).
3. **Addressing.** First token `@X` (case-insensitive). Worker handles match `WORKER_RE`;
   `ALL` and `ORCH` are reserved words. ORCH knows the joined workers: for an unknown `@X` it
   queues a plain reply listing them and emits no event. Workers act only on their own name
   and `@ALL`.
4. **ORCH side.** `HUMAN` event `{id, time, title, text, to}`. Plain controls reuse
   `on_control` with `hid = "P-" + relay_id` and a freshness check on relay `time`, so
   `control_outcomes` idempotency still applies. The answer goes out as a plain mirror line, not
   a CT1 REPLY, through a `plain_outbox` in the state file (drained by `flush`; a 4xx drops the
   item with a note, other errors keep it). Plain text is built by separate helpers, so the signed
   `REPLY` text of a signed CONTROL does not change. `!help` and unknown `@NAME` use the same path.
5. **Worker side.** `worker_state.json` gains `human_inbox` (list). `next_order` returns the
   first inbox item before claiming, only when no order is active and no terminal is pending.
   Exit code 7 is new and unused today. `run-worker` handles the inbox between orders with a
   second spawn using `CT_HUMAN_TEXT` and `CT_PROMPT`; the last `REPLY=` line is published.
6. **Publishing plain lines.** `Transport.publish_plain(text, title, tags)` uses curl
   `-H "Title: <handle> (<role>)" -H "Tags: ct-mirror"` with the body on stdin. It shares `publish_lock`
   and the 429 rules. Parts are cut by bytes at the relay limit (4,096 for ntfy.sh, 60,000 for
   AgentNtfy profile, 4,096 for unknown), each part starting `(k/n) `; at most 10 parts.
7. **Secrets.** Reply text is checked for the key hex and the bearer before publishing; a match
   refuses the publish.
8. **Lease.** Only the lease holder handles human lines; a standby ignores them.

9. **Exit codes.** One table `EXIT_CODES` (code, name, meaning) drives `main()`, `ct role worker`,
   `roles/worker.md` and a test. `argparse` errors go through a parser subclass that exits 64.
   `main()` maps `QuotaExhausted` 75, `NoActive` 8, usage 64, `CtError` 6, any other exception
   70 (`CRASH: <type>: <msg>`). A missing runtime dir or config raises `NOT_JOINED` (exit 6).
10. **Agent text from constants.** `EXIT_CODES`, `EVENTS` and `RESULT_FORMAT` build `ROLE_WORKER`,
    `ROLE_ORCH`, the order prompt and `ct prompt`. ROLE_ORCH is one rule per line.
11. **Docs.** README sections: Install, Quick start, Agents, Relays, Reference. F41: the claude
    and codex presets stay marked untested; they need paid logins, which tests never use.

## Risks

- Anyone with the topic can chat with the model (prompt injection into ORCH or agents). Accepted
  by the owner; the read-only boundary limits what any model can do.
- Patrol-driven ORCH answers only on its next patrol (up to 5 min).
- A firewall may block some reply text; the command fails loudly so the model can rephrase.
