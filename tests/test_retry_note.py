def claim(world, orch, w):
    code, d = w.next_order(timeout=3)
    assert code == 0
    orch.poll(1)
    return d


def test_result_event_and_status_carry_note(world, ct, capsys, monkeypatch):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "x")
    claim(world, orch, w)
    assert w.finish("RESULT", {"verdict": "OK", "link": "L", "note": "N1"})
    orch.poll(1)
    ev = [e for e in orch.store.read()["events"] if e["event"] == "RESULT"][-1]
    assert ev["oid"] == oid and ev["note"] == "N1" and ev["link"] == "L"
    monkeypatch.setenv("CT_HOME", orch.home)
    ct.cmd_orch_status(None)
    import json
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-2])
    assert out["attempts"][oid]["note"] == "N1"


def test_status_shows_error_reason(world, ct, capsys, monkeypatch):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "x")
    claim(world, orch, w)
    assert w.finish("ERROR", {"reason": "boom"})
    orch.poll(1)
    monkeypatch.setenv("CT_HOME", orch.home)
    ct.cmd_orch_status(None)
    import json
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-2])
    assert out["attempts"][oid]["reason"] == "boom"


def test_retry_of_claimed_cancels_original(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    orch.create_order("W1", "VERIFY", "x", oid="X")
    claim(world, orch, w)
    assert w.store.read()["active"]["order"]["oid"] == "X"
    orch.create_order("W1", "VERIFY", "y", oid="R", retry_of="X")
    a = orch.store.read()["attempts"]["X"]
    assert a["state"] == ct.TERMINAL and a["outcome"] == "CANCELLED"
    assert a["reason"] == "retried"
    cancels = [ct.parse_wire(orch.key, x) for x in world.relay.lines("CANCEL")]
    assert [c.body.get("oid") for c in cancels] == ["X"]
    assert cancels[0].to == "W1"
    world.cycle(w)
    assert w.store.read()["active"] is None
    w.poll(1)
    code, d = w.next_order(timeout=3)
    assert code == 0
    assert w.store.read()["active"]["order"]["oid"] == "R"


def test_retry_of_terminal_sends_no_cancel(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    orch.create_order("W1", "VERIFY", "x", oid="X")
    claim(world, orch, w)
    assert w.finish("ERROR", {"reason": "bad"})
    orch.poll(1)
    orch.create_order("W1", "VERIFY", "y", oid="R", retry_of="X")
    assert world.relay.count("CANCEL") == 0
    assert orch.store.read()["attempts"]["X"]["outcome"] == "ERROR"
