def active_worker(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "read-only")
    code, d = w.next_order(timeout=3)
    assert code == 0
    return orch, w, oid


def restart(world, ct, w):
    t = ct.Transport(world.cfg["server"], world.cfg["topic"])
    t.poll_mode, t.pub_timeout = True, 1
    return ct.Worker("W1", w.home, t)


def test_pending_terminal_survives_publish_timeout_and_retries(world, ct):
    orch, w, oid = active_worker(world, ct)
    world.relay.faults.append({"kind": "drop_timeout", "match": "|RESULT|"})
    assert w.finish("RESULT", {"verdict": "MERGE"}) is False
    st = w.store.read()
    pt = st["pending_terminal"]
    assert pt["order_id"] == oid and pt["wire_frame"].split("|")[2] == pt["frame_id"]
    assert st["active"] is not None                  # not cleared without 2xx
    assert world.relay.count("RESULT") == 0
    w2 = restart(world, ct, w)                       # crash + restart
    assert w2.flush_terminal() is True
    st = w2.store.read()
    assert st["pending_terminal"] is None and st["active"] is None
    assert st["last_completed_order_id"] == oid
    assert world.relay.count("RESULT") == 1
    world.cycle(orch)
    ev = [e for e in orch.store.read()["events"] if e["event"] == "RESULT"]
    assert len(ev) == 1 and ev[0]["verdict"] == "MERGE"


def test_ambiguous_timeout_retry_is_same_frame_and_idempotent_at_orch(world, ct):
    orch, w, oid = active_worker(world, ct)
    world.relay.faults.append({"kind": "timeout", "match": "|ERROR|"})
    assert w.finish("ERROR", {"reason": "boom"}) is False
    first = w.store.read()["pending_terminal"]["wire_frame"]
    # a second `done` with other content reuses the persisted frame
    assert w.finish("RESULT", {"verdict": "MERGE"}) is True
    assert world.relay.lines("ERROR") == [first, first]   # same id/wire twice
    world.cycle(orch)
    ev = [e for e in orch.store.read()["events"] if e["event"] in ("RESULT", "ERROR")]
    assert len(ev) == 1 and ev[0]["event"] == "ERROR"
    assert orch.store.read()["attempts"][oid]["state"] == ct.TERMINAL


def test_no_new_order_claimed_while_terminal_pending(world, ct):
    orch, w, oid = active_worker(world, ct)
    oid2 = orch.create_order("W1", "VERIFY", "second")
    world.relay.faults.append({"kind": "drop_timeout", "match": "|RESULT|"})
    w.finish("RESULT", {"verdict": "OK"})
    w.poll(1)
    st = w.store.read()
    assert st["active"]["order"]["oid"] == oid
    assert [o["oid"] for o in st["queue"]] == [oid2]
    assert w.can_claim(st) is False


def test_done_without_active_order_errors(world, ct):
    import pytest
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    with pytest.raises(ct.NoActive):
        w.finish("RESULT", {"verdict": "OK"})


def test_permanently_rejected_terminal_is_replaced_not_wedged(world, ct):
    orch, w, oid = active_worker(world, ct)
    world.relay.faults.append({"kind": "403", "match": "|RESULT|"})
    assert w.finish("RESULT", {"verdict": "OK", "note": "|cmd=x"}) is True
    st = w.store.read()
    assert st["pending_terminal"] is None and st["active"] is None
    assert world.relay.count("RESULT") == 0
    assert world.relay.count("ERROR", "terminal_rejected") == 1
    world.cycle(orch)
    assert orch.store.read()["attempts"][oid]["outcome"] == "ERROR"


def test_transient_failure_keeps_original_result(world, ct):
    orch, w, oid = active_worker(world, ct)
    world.relay.faults.append({"kind": "500", "match": "|RESULT|"})
    assert w.finish("RESULT", {"verdict": "MERGE"}) is False
    assert w.flush_terminal() is True
    assert world.relay.count("RESULT", "verdict=MERGE") == 1
