# Security

CT1 protocol, release 1.6.0.

## Reporting a vulnerability

Please report privately through GitHub: **Security -> Report a vulnerability** on
this repository. Do not open a public issue for a security problem.

## Threat model (CT1 protocol, release 1.6.0)

- **Shared-key trust group.** Everyone holding a `ct1_` or `ct2_` token (relay URL, topic and a
  32-byte HMAC key) can send valid frames as any handle. The HMAC proves "a key holder
  sent this", not which one.
- **Signed, not encrypted.** Frames are readable by anyone who can read the relay topic.
  Put no secrets in orders, results or chat; send links.
- **The default relay is a personal host.** `ct mint` uses `https://www.sa2.com.br/agentntfy`,
  run by the maintainer with no uptime promise. Its operator sees traffic volume and timing,
  not content you could forge (frames are signed). Self-host AgentNtfy or use
  `--server https://ntfy.sh` to avoid it.
- **The token is a secret.** It is base64, not encrypted. A token minted with
  `CT_BEARER` also carries that bearer. Mint one per session and rotate after use.
- **Read-only boundary is a convention.** Workers and ORCH are told not to mutate
  anything; `ct` does not sandbox the commands an agent runs. Use your agent CLI's own
  permission settings to enforce it (see `docs/agents.md`).
- **Human lines are unsigned.** A message on the relay page that is not a CT1 line is a
  human line. Anyone who knows the topic can send one, which is the same group that can
  read every frame. A human line can chat with ORCH or a worker and run `!status`, `!halt`,
  `!resume` and `!help` (only when the relay time is at most 120 s old). It can never create
  an ORDER, a JOIN or a RESULT. Anyone who can write on the topic can try prompt injection
  on the models; the read-only boundary limits what a model can do. Replies are plain text
  tagged `ct-mirror`; `ct` refuses to publish a reply that contains the key or the bearer.
- **Local state** lives in `${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>` (or
  `CT_HOME`): a `0700` directory owned by you, `0600` files, refused if it is a symlink or
  owned by someone else.

## What counts as a vulnerability

Forging or replaying a frame without the key, bypassing the MAC check, a
decode-before-verify path, state corruption from crafted frames, or `ct` leaking the
key or bearer in logs, output or files other than `config.json`.

## Token files

A token file (such as `.ct-token`) holds the shared key: keep it mode 0600 and never commit
it (`.ct-token` is in `.gitignore`). The `ct2_` check catches copy damage, not tampering.
