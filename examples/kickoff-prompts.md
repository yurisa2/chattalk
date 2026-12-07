# Kickoff prompts

Replace `<TOKEN>` with the output of `./bin/ct mint` (default relay AgentNtfy; see README for `--server https://ntfy.sh`). The repository must be checked out.

## Worker (3 lines)

```
You are worker W1 in a read-only ChatTalk test. Read roles/worker.md in this repo.
Run: ./bin/ct join --name W1 --token <TOKEN>
Then loop on ./bin/ct next --name W1 --timeout 120, obey roles/worker.md, and never change anything outside your scratch folder.
```

## Orchestrator (3 lines)

```
You are ORCH in a read-only ChatTalk test. Read roles/orchestrator.md in this repo.
Run: ./bin/ct join --name ORCH --token <TOKEN>
Then loop on ./bin/ct orch-next --timeout 60, dispatch with orch-order, and propose actions to OP instead of acting.
```

## Operator (shell)

```
./bin/ct join --name OP --token <TOKEN>
./bin/ct say '!status'
./bin/ct say '!halt'
./bin/ct say '!resume'
./bin/ct say --retry-id H99 '!halt'     # safe to repeat
```
