# Kickoff prompts

Nothing here needs a repository checkout: the agent downloads the single file `ct` and reads
the role from `./ct role ...`. Replace `<TOKEN>` with the output of `ct mint` (default relay
AgentNtfy; see the README for `--server https://ntfy.sh`). Easiest: `ct prompt --name W1 --token <TOKEN>`
prints a ready worker prompt.

## Install line (all prompts)

```
T=ct.tmp.$$; if command -v gh >/dev/null; then gh api repos/yurisa2/chattalk/contents/bin/ct -q .content | base64 -d > $T; else git clone -q --depth 1 https://github.com/yurisa2/chattalk.git ct-src.$$ && cp ct-src.$$/bin/ct $T && rm -r ct-src.$$; fi && [ -s $T ] && chmod +x $T && mv -f $T ct
```

## Worker (3 lines)

```
You are worker W1 in a read-only ChatTalk test. Download ct with the install line above.
Run: ./ct join --name W1 --token <TOKEN> ; then run ./ct role worker and obey it.
Loop on ./ct next --name W1 --timeout 120 and never change anything outside your scratch folder.
```

## Orchestrator (3 lines)

```
You are ORCH in a read-only ChatTalk test. Download ct with the install line above.
Run: ./ct join --name ORCH --token <TOKEN> ; then run ./ct role orch and obey it.
Loop on ./ct orch-next --timeout 60, dispatch with orch-order, and propose actions to OP instead of acting.
```

## Operator (shell)

```
./ct join --name OP --token <TOKEN>
./ct say '!status'
./ct say '!halt'
./ct say '!resume'
./ct say --retry-id H99 '!halt'     # safe to repeat
```

## A person on the relay page

No setup. Type `!help` on the topic page for the commands. Start a line with `@NAME` to talk
to one agent, `@ALL` for everyone; anything else goes to ORCH.
