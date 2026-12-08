import re


def test_join_ack_handshake(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.node(ct.Worker, "W1")
    st = w.store.read()
    assert st["state"] == "JOINING" and st["gen"] is None
    assert re.match(r"^\d{13}-[0-9a-f]{4}$", st["inst"])
    world.cycle(w, orch, w)
    st = w.store.read()
    assert st["state"] == "ACTIVE" and st["gen"] == 1
    f = orch.store.read()
    assert f["workers"]["W1"]["inst"] == st["inst"]
    assert world.relay.count("JOIN_ACK") == 1
    assert world.relay.count("HELLO") == 1        # OP/ORCH never HELLO


def test_lost_join_ack_retry_and_buffered_order(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    w = world.node(ct.Worker, "W1")
    world.relay.hide = lambda t: t.split("|")[5] == "JOIN_ACK"
    world.cycle(w, orch, w)
    assert w.store.read()["state"] == "JOINING"
    # ORCH registered the worker, so an order can be targeted at it
    oid = orch.create_order("W1", "VERIFY", "read-only")
    world.cycle(w)
    st = w.store.read()
    assert st["state"] == "JOINING"
    assert [o["oid"] for o in st["pending_join_orders"]] == [oid]
    assert st["queue"] == []
    # retry HELLO after 15 s with same inst and fresh ts; JOIN_ACK now visible
    world.relay.hide = None
    inst = st["inst"]
    clock.advance(16)
    world.cycle(w, orch, w)
    st = w.store.read()
    assert st["state"] == "ACTIVE" and st["gen"] == 1 and st["inst"] == inst
    assert [o["oid"] for o in st["queue"]] == [oid]       # promoted
    assert st["pending_join_orders"] == []
    assert world.relay.count("HELLO") == 2
    assert orch.store.read()["workers"]["W1"]["gen"] == 1  # no gen bump


def test_hello_backoff_schedule_and_give_up(world, ct, clock):
    w = world.node(ct.Worker, "W1")
    sent = []
    for step in (0, 15, 30, 60, 60, 60, 60):    # tries at 0, 15, 45, 105, then 225
        clock.advance(step)
        w.maybe_hello()
        sent.append(w.store.read()["hello_tries"])
    assert sent == [1, 2, 3, 4, 4, 5, 5]
    assert w.store.read()["state"] == "JOINING"      # no give-up after 5 tries
    # too early: nothing new is queued
    w2 = world.node(ct.Worker, "W2")
    w2.maybe_hello()
    w2.maybe_hello()
    assert w2.store.read()["hello_tries"] == 1


def test_hello_freshness_and_retired_inst(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    clock.t = float(int(clock.t))
    now = int(clock.t)
    i1, i2 = "1700000000000-aaaa", "1700000000001-bbbb"
    world.feed(orch, world.hello("W1", i1, ts=now - 121))
    world.feed(orch, world.hello("W1", i1, ts=now + 121))
    assert orch.store.read()["workers"] == {}
    world.feed(orch, world.hello("W1", i1, ts=now - 120))
    assert orch.store.read()["workers"]["W1"]["gen"] == 1
    world.feed(orch, world.hello("W1", i2, ts=now))
    f = orch.store.read()
    assert f["workers"]["W1"] == dict(f["workers"]["W1"], inst=i2, gen=2)
    assert i1 in f["retired_insts"]
    world.feed(orch, world.hello("W1", i1, ts=now))       # retired: ignored
    assert orch.store.read()["workers"]["W1"]["inst"] == i2
    for bad in ("OP", "ORCH"):
        world.feed(orch, world.hello(bad, i1, ts=now))
    assert sorted(orch.store.read()["workers"]) == ["W1"]


def test_latest_hello_wins_and_supersede_exits_old_worker(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    old = world.join_worker(orch, "W1", tag="w1-old")
    oid = orch.create_order("W1", "VERIFY", "x")
    new = world.node(ct.Worker, "W1", "w1-new")
    world.cycle(new, orch, new, old)
    f = orch.store.read()
    assert f["workers"]["W1"]["gen"] == 2
    assert f["workers"]["W1"]["inst"] == new.store.read()["inst"]
    assert f["attempts"][oid]["outcome"] == "ORPHANED"
    assert new.store.read()["state"] == "ACTIVE" and new.store.read()["gen"] == 2
    assert old.store.read()["state"] == "SUPERSEDED"
    code, d = old.next_order(timeout=1)
    assert code == 4 and d["state"] == "SUPERSEDED"
    assert world.relay.count("SUPERSEDE") == 1


def test_order_for_old_instance_is_ignored(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "x")
    f = orch.store.read()
    wire = f["attempts"][oid]["wire"].replace("target_inst=", "target_inst=9")
    # a forged change breaks the mac; rebuild a valid one for another inst
    forged = ct.make_frame(world.key, "ORCH", "W1", "ORDER", {
        "task": "VERIFY", "focus": "", "target_inst": "1-aaaa", "target_gen": 1,
        "halt_epoch": 0}, fid="zzz")
    world.feed(w, forged)
    assert all(o["oid"] != "zzz" for o in w.store.read()["queue"])
    del wire


def test_hello_every_120s_while_waiting(world, ct, clock):
    w = world.node(ct.Worker, "W1")
    times = []
    for i in range(0, 1200, 5):                      # 20 minutes in 5 s steps
        before = w.store.read()["hello_tries"]
        w.maybe_hello()
        if w.store.read()["hello_tries"] > before:
            times.append(i)
        clock.advance(5)
    assert times[:4] == [0, 15, 45, 105]
    gaps = [b - a for a, b in zip(times[3:], times[4:])]
    assert gaps and all(g == 120 for g in gaps)


def test_patrol_orch_answers_after_5_minutes_no_exit_5(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    w = world.node(ct.Worker, "W1")
    for _ in range(60):                              # 5 minutes with no ORCH reading
        w.maybe_hello()
        clock.advance(5)
    assert w.store.read()["state"] == "JOINING"
    world.cycle(w, orch, w)
    assert w.store.read()["state"] == "ACTIVE"


def test_join_failed_after_30_minutes_prints_join_command(world, ct, clock, monkeypatch,
                                                          capsys):
    w = world.node(ct.Worker, "W1")
    w.maybe_hello()
    clock.advance(1799)
    w.maybe_hello()
    assert w.store.read()["state"] == "JOINING"
    clock.advance(121)
    monkeypatch.setenv("CT_HOME", w.home)
    assert ct.main(["next", "--name", "W1", "--timeout", "1"]) == 5
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1] == "NEXT: ./ct join --name W1 --token <TOKEN>"
