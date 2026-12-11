import os
import time


def prepare(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "read-only")
    world.cycle(w)
    assert [o["oid"] for o in w.store.read()["queue"]] == [oid]
    return orch, w, oid


def crash_after(w, handoff_state):
    """Simulate a crash with the active order persisted in `handoff_state`."""
    with w.store.txn() as s:
        w.claim(s)
        s["active"]["h"] = handoff_state
    w.flush()


def restart(world, ct, w):
    t = ct.Transport(world.cfg["server"], world.cfg["topic"])
    t.poll_mode, t.pub_timeout = True, 1
    return ct.Worker("W1", w.home, t)


def errors(world):
    return [x for x in world.relay.lines("ERROR") if "handoff_uncertain" in x]


def test_spawner_launching_is_uncertain_and_never_relaunched(world, ct, tmp_path):
    orch, w, oid = prepare(world, ct)
    crash_after(w, "LAUNCHING")
    marker = tmp_path / "marker"
    cmd = "echo ran >> %s" % marker
    w2 = restart(world, ct, w)
    w2.run_worker(cmd, max_loops=1)
    assert not marker.exists()                      # no double launch
    assert len(errors(world)) == 1
    assert w2.store.read()["active"] is None
    w3 = restart(world, ct, w)
    w3.run_worker(cmd, max_loops=2)
    assert len(errors(world)) == 1                  # no double emit
    assert not marker.exists()
    world.cycle(orch)
    ev = [e for e in orch.store.read()["events"] if e["event"] == "ERROR"]
    assert ev and ev[0]["reason"] == "handoff_uncertain" and ev[0]["oid"] == oid


def test_spawner_handed_off_state_is_uncertain_too(world, ct):
    orch, w, oid = prepare(world, ct)
    crash_after(w, "HANDED_OFF")
    restart(world, ct, w).run_worker("true", max_loops=1)
    assert len(errors(world)) == 1


def test_spawner_claimed_only_is_safe_to_launch(world, ct, tmp_path):
    orch, w, oid = prepare(world, ct)
    crash_after(w, "CLAIMED")
    marker = tmp_path / "m2"
    w2 = restart(world, ct, w)
    w2.run_worker("echo ran >> %s; echo VERDICT=MERGE LINK=http://x/1" % marker,
                  max_loops=1)
    for _ in range(40):
        w2.check_child()
        if w2.proc is None:
            break
        time.sleep(0.1)
    assert marker.read_text().count("ran") == 1
    assert world.relay.count("RESULT", "verdict=MERGE") == 1
    assert world.relay.count("ERROR") == 0


def test_spawner_end_to_end_and_cancel_kills_process_group(world, ct, tmp_path):
    orch, w, oid = prepare(world, ct)
    w.proc = None
    w.launch("sleep 30 & sleep 30; wait")
    st = w.store.read()
    pgid = st["active"]["pgid"]
    assert st["active"]["h"] == "RUNNING"
    cancel = ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                           {"scope": "ALL", "halt_epoch": 1})
    world.feed(w, cancel)
    assert w.store.read()["active"] is None and w.store.read()["halt_epoch"] == 1
    assert w.proc.wait(timeout=5) is not None       # whole group killed
    try:
        os.killpg(pgid, 0)
        alive = True
    except ProcessLookupError:
        alive = False
    assert not alive
    w.check_child()
    assert world.relay.count("RESULT") == 0 and world.relay.count("ERROR") == 0


def test_interactive_active_order_is_reprinted_then_abandon(world, ct, capsys):
    orch, w, oid = prepare(world, ct)
    crash_after(w, "HANDED_OFF")
    w2 = restart(world, ct, w)
    for _ in range(2):                               # reprinted until done
        code, d = w2.next_order(timeout=1)
        assert code == 0 and d["kind"] == "active_order" and d["oid"] == oid
        assert d["task"] and "focus" in d
    assert w2.store.read()["active"] is not None     # nothing silently changed
    assert world.relay.count("ERROR") == 0
    code, d = w2.next_order(timeout=1, resume_active=True)
    assert code == 0 and d["oid"] == oid
    assert world.relay.count("ERROR") == 0
    code, d = w2.next_order(timeout=1, abandon_active=True)
    assert len(errors(world)) == 1
    assert w2.store.read()["active"] is None
    code, d = w2.next_order(timeout=1)
    assert code == 2                                  # nothing re-emitted
    assert len(errors(world)) == 1


def test_interactive_launching_is_reprinted(world, ct):
    orch, w, oid = prepare(world, ct)
    crash_after(w, "LAUNCHING")
    code, d = restart(world, ct, w).next_order(timeout=1)
    assert code == 0 and d["kind"] == "active_order"


def test_done_ends_the_reprint(world, ct):
    orch, w, oid = prepare(world, ct)
    crash_after(w, "HANDED_OFF")
    w2 = restart(world, ct, w)
    assert w2.next_order(timeout=1)[0] == 0
    assert w2.finish("RESULT", {"verdict": "OK"})
    code, d = w2.next_order(timeout=0)
    assert code == 2 and d["state"] == "NO_ORDER"


def test_interactive_normal_flow_prints_order_once(world, ct, capsys):
    orch, w, oid = prepare(world, ct)
    code, d = w.next_order(timeout=3)
    assert code == 0
    printed = capsys.readouterr().out.strip().splitlines()
    assert len(printed) == 1 and oid in printed[0]
    assert w.store.read()["active"]["h"] == "HANDED_OFF"
    assert world.relay.count("ACK") == 1
