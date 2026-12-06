def test_early_ack_during_dispatching_is_not_regressed(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    world.relay.faults.append({"kind": "timeout", "match": "|ORDER|"})
    oid = orch.create_order("W1", "VERIFY", "read-only")
    att = orch.store.read()["attempts"][oid]
    assert att["state"] == ct.DISPATCHING            # publish outcome unknown
    assert world.relay.count("ORDER") == 1           # relay did store it
    code, d = w.next_order(timeout=3)                # worker claims + ACKs
    assert code == 0
    orch.poll(1)                                      # ACK arrives first
    att = orch.store.read()["attempts"][oid]
    assert att["state"] == ct.CLAIMED                # early ACK accepted
    n = world.relay.count("ORDER")
    orch.flush()
    orch.flush()
    assert orch.store.read()["attempts"][oid]["state"] == ct.CLAIMED
    assert world.relay.count("ORDER") == n           # not re-published after ACK
    assert set(x.split("|")[2] for x in world.relay.lines("ORDER")) == {oid}


def test_publish_2xx_after_ack_race_never_regresses(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    real = orch.t.publish

    def racing(line):
        real(line)
        if line.split("|")[5] == "ORDER":
            att = orch.store.read()["attempts"]
            oid = line.split("|")[2]
            ack = ct.make_frame(world.key, "W1", "ORCH", "ACK", {
                "oid": oid, "inst": w.store.read()["inst"], "gen": 1})
            world.feed(orch, ack)
        return True

    orch.t.publish = racing
    oid = orch.create_order("W1", "VERIFY", "x")
    assert orch.store.read()["attempts"][oid]["state"] == ct.CLAIMED
    assert orch.store.read()["attempts"][oid]["published"] is True


def test_states_are_monotonic(ct):
    o = ct.Orch.__new__(ct.Orch)
    att = {"state": ct.CLAIMED}
    o.advance(att, ct.DISPATCHED)
    assert att["state"] == ct.CLAIMED
    o.advance(att, ct.TERMINAL)
    assert att["state"] == ct.TERMINAL
    assert ct.DISPATCHING < ct.DISPATCHED < ct.CLAIMED < ct.TERMINAL


def test_ack_from_wrong_instance_is_ignored(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "x")
    bad = ct.make_frame(world.key, "W1", "ORCH", "ACK", {
        "oid": oid, "inst": "1700000000000-ffff", "gen": 1})
    world.feed(orch, bad)
    assert orch.store.read()["attempts"][oid]["state"] == ct.DISPATCHED
    del w


def test_pending_controls_publish_before_dispatch(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    world.join_worker(orch)
    world.relay.faults.append({"kind": "500", "match": "|ORDER|"})
    oid = orch.create_order("W1", "VERIFY", "x")
    assert orch.store.read()["attempts"][oid]["state"] == ct.DISPATCHING
    with orch.store.txn() as st:
        orch.queue(st, ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                                     {"scope": "ALL", "halt_epoch": 0}))
    orch.flush()
    kinds = [x.split("|")[5] for x in world.relay.lines()]
    assert kinds.index("CANCEL") < kinds.index("ORDER")
