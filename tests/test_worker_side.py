"""Worker side of self-healing dispatch: state guard, working STATUS after claim."""
import json
import os

import pytest


def join(ct, tok, name, home, monkeypatch, capsys):
    monkeypatch.setenv("CT_HOME", str(home))
    code = ct.main(["join", "--name", name, "--token", tok])
    capsys.readouterr()
    return code


def test_fleet_folder_is_refused(ct, relay, tmp_path, monkeypatch, capsys):
    tok = ct.mint_token(relay.url)
    fleet = tmp_path / "fleet"
    assert join(ct, tok, "HUANG", fleet / "HUANG", monkeypatch, capsys) == 0
    assert join(ct, tok, "QWEN", fleet / "QWEN", monkeypatch, capsys) == 0
    monkeypatch.setenv("CT_HOME", str(fleet))
    assert ct.main(["join", "--name", "BIGPICKLE", "--token", tok]) == 6
    assert "fleet folder" in capsys.readouterr().err
    assert sorted(os.listdir(str(fleet))) == ["HUANG", "QWEN"]   # wrote nothing


def test_another_agents_state_is_refused(ct, relay, tmp_path, monkeypatch, capsys):
    tok = ct.mint_token(relay.url)
    home = tmp_path / "one"
    assert join(ct, tok, "HUANG", home, monkeypatch, capsys) == 0
    assert ct.main(["join", "--name", "QWEN", "--token", tok]) == 6
    err = capsys.readouterr().err
    assert "HUANG" in err and "QWEN" in err
    assert ct.main(["next", "--name", "QWEN", "--timeout", "0"]) == 6
    assert "HUANG" in capsys.readouterr().err
    assert join(ct, tok, "HUANG", home, monkeypatch, capsys) == 0   # own name: fine


def test_default_path_is_per_name(ct, relay, tmp_path, monkeypatch, capsys):
    tok = ct.mint_token(relay.url)
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert ct.main(["join", "--name", "HUANG", "--token", tok]) == 0
    assert ct.main(["join", "--name", "QWEN", "--token", tok]) == 0
    d = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert d["home"].endswith("/QWEN")


def test_claim_sends_ack_then_working_status(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    world.cfg.pop("heartbeat", None)
    oid = orch.create_order("W1", "VERIFY", "x")
    world.cycle(w)
    assert w.next_order(0)[0] == 0
    lines = [ct.parse_wire(world.key, x) for x in world.relay.lines()]
    seq = [(f.type, f.body.get("state"), f.body.get("oid"))
           for f in lines if f.type in ("ACK", "STATUS") and f.frm == "W1"]
    assert seq[-2:] == [("ACK", None, oid), ("STATUS", "working", oid)]
