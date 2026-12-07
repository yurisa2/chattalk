"""ORCH lease: claim, standby, tie-break, takeover, fencing. Fake clock, mock relay."""
import pytest

TTL = 60
INST = "1700000000000-abcd"


def lease_frames(world):
    out = []
    for _, _, text in world.relay.msgs:
        fr = world.ct.parse_wire(world.key, text)
        if fr.type == "LEASE":
            out.append(fr)
    return out


def frames(world, typ):
    return [f for f in (world.ct.parse_wire(world.key, m[2]) for m in world.relay.msgs)
            if f.type == typ]


def holder(world, clock, tag="ORCH", ttl=TTL):
    """An ORCH that has waited out the claim."""
    o = world.node(world.ct.Orch, "ORCH", tag)
    o.start_lease(ttl)
    clock.advance(ttl)
    o.lease_tick()
    return o


def other_lease(world, epoch, inst=INST, ttl=TTL, ts=None):
    return world.ct.make_frame(world.key, "ORCH", "*", "LEASE",
                               {"orch": inst, "lease": epoch, "ttl": ttl}, ts=ts)


def test_lease_frame_roundtrip_and_old_parser_drops_it(world, ct, monkeypatch):
    wire = other_lease(world, 3)
    fr = ct.parse_wire(world.key, wire)
    assert fr.type == "LEASE" and fr.body == {"orch": INST, "lease": "3", "ttl": "60"}
    monkeypatch.setattr(ct, "TYPES", ct.TYPES - {"LEASE"})     # a v1.1 parser
    with pytest.raises(ct.CodecError):
        ct.parse_wire(world.key, wire)


def test_first_orch_claims_lease_1_after_one_ttl_and_renews(world, ct, clock):
    o = world.node(ct.Orch, "ORCH")
    o.start_lease(TTL)
    world.feed(o, world.hello("W1", "1700000000000-aaaa", ts=int(clock())))
    o.lease_tick()
    assert lease_frames(world) == [] and o.store.read()["lease_role"] == "claiming"
    assert o.store.read()["workers"] == {}                      # not serving yet
    clock.advance(TTL)
    o.lease_tick()
    st = o.store.read()
    assert st["lease_role"] == "holder" and st["lease"] == 1
    assert [f.body["lease"] for f in lease_frames(world)] == ["1"]
    clock.advance(TTL // 3 - 1)
    o.lease_tick()
    assert len(lease_frames(world)) == 1                        # not yet
    clock.advance(1)
    o.lease_tick()
    assert len(lease_frames(world)) == 2                        # renewed at ttl/3


def test_serving_frames_carry_lease_and_workers_follow(world, ct, clock):
    o = holder(world, clock)
    w = world.node(ct.Worker, "W1")
    world.cycle(w, o, w)
    ack = frames(world, "JOIN_ACK")[0]
    assert ack.body["lease"] == "1"
    o.create_order("W1", "VERIFY", "x", oid="o1")
    assert frames(world, "ORDER")[0].body["lease"] == "1"
    world.cycle(w)
    assert w.store.read()["lease_seen"] == 1
    assert w.store.read()["queue"][0]["oid"] == "o1"


def test_second_orch_stands_by_and_answers_nothing(world, ct, clock):
    a = holder(world, clock, "ORCH")
    b = world.node(ct.Orch, "ORCH", "ORCH2")
    b.start_lease(TTL)
    b.poll(1)                                  # sees A's fresh LEASE
    b.lease_tick()
    assert b.store.read()["lease_role"] == "standby"
    clock.advance(TTL)                         # even past its own claim time
    b.poll(1)
    before = len(world.relay.msgs)
    fr = world.feed(b, world.hello("W1", "1700000000000-aaaa", ts=int(clock())))
    world.feed(b, world.control("status", "C1", ts=int(clock())))
    b.flush()
    assert fr.type == "HELLO" and b.store.read()["workers"] == {}
    assert len(world.relay.msgs) == before
    with pytest.raises(ct.OrchError) as e:
        b.create_order("W1", "VERIFY", "x")
    assert e.value.code == "LEASE_HELD"
    with pytest.raises(ct.OrchError):
        b.reply("H1", "hi")
    with pytest.raises(ct.OrchError):
        b.next_event(1)
    a.recover()


def test_one_shot_command_refused_while_other_lease_is_live(world, ct, clock):
    o = world.node(ct.Orch, "ORCH")                   # interactive ORCH, no lease
    world.feed(o, other_lease(world, 4, ts=int(clock())))
    with pytest.raises(ct.OrchError) as e:
        o.create_order("W1", "VERIFY", "x")
    assert e.value.code == "LEASE_HELD"
    clock.advance(TTL + 1)                            # expired: allowed again
    with pytest.raises(ct.OrchError) as e2:
        o.create_order("W1", "VERIFY", "x")
    assert e2.value.code == "UNKNOWN_WORKER"


def test_equal_epoch_claims_settle_on_lower_instance(world, ct, clock):
    a = world.node(ct.Orch, "ORCH", "A")
    b = world.node(ct.Orch, "ORCH", "B")
    a.start_lease(TTL)
    b.start_lease(TTL)
    clock.advance(TTL)
    a.lease_tick()
    b.lease_tick()
    assert a.store.read()["lease"] == b.store.read()["lease"] == 1
    for n in (a, b):
        n.poll(1)
    roles = {n.store.read()["orch_inst"]: n.store.read()["lease_role"] for n in (a, b)}
    low = min(roles)
    assert roles[low] == "holder"
    assert [r for i, r in roles.items() if i != low] == ["standby"]


def test_standby_takes_over_once_and_alerts_op_once(world, ct, clock):
    a = holder(world, clock, "ORCH")
    b = world.node(ct.Orch, "ORCH", "ORCH2")
    b.start_lease(TTL)
    b.poll(1)
    b.lease_tick()
    assert b.store.read()["lease_role"] == "standby"
    clock.advance(TTL - 5)                     # A is silent but not yet expired
    b.lease_tick()
    assert b.store.read()["lease_role"] == "standby"
    clock.advance(10)                          # a full ttl without a renewal
    b.lease_tick()
    st = b.store.read()
    assert st["lease_role"] == "holder" and st["lease"] == 2
    b.lease_tick()
    alerts = [f for f in frames(world, "ALERT") if f.id.startswith("TK-")]
    assert len(alerts) == 1 and alerts[0].to == "OP" and alerts[0].body["lease"] == "2"
    a.recover()


def test_worker_ignores_lower_lease_and_accepts_old_orch(world, ct, clock):
    old = world.node(ct.Orch, "ORCH")                 # v1.1 style: no lease at all
    w = world.join_worker(old)
    assert w.store.read()["state"] == "ACTIVE" and w.store.read()["lease_seen"] == 0
    st = w.store.read()
    mk = lambda lease, oid: ct.make_frame(world.key, "ORCH", "W1", "ORDER", dict(
        {"task": "VERIFY", "focus": "", "target_inst": st["inst"],
         "target_gen": st["gen"], "halt_epoch": 0}, **({"lease": lease} if lease else {})),
        fid=oid)
    world.feed(w, mk(2, "new1"))
    assert w.store.read()["lease_seen"] == 2
    world.feed(w, mk(1, "stale1"))                    # lower lease: ignored
    world.feed(w, mk(0, "stale0"))                    # no lease: ignored
    assert [o["oid"] for o in w.store.read()["queue"]] == ["new1"]


def test_worker_rejoins_new_orch_after_takeover_and_gets_work(world, ct, clock):
    a = holder(world, clock, "ORCH")
    w = world.node(ct.Worker, "W1")
    world.cycle(w, a, w)
    assert w.store.read()["state"] == "ACTIVE" and w.store.read()["lease_seen"] == 1
    clock.advance(3 * TTL)                            # A is gone
    b = world.node(ct.Orch, "ORCH", "ORCH2")
    b.start_lease(TTL)
    b.poll(1)                                         # reads A's expired lease
    clock.advance(TTL)
    b.lease_tick()
    assert b.store.read()["lease"] == 2
    world.cycle(w, b, w)
    assert w.store.read()["lease_seen"] == 2
    assert "W1" in b.store.read()["workers"]          # rebuilt by the re-HELLO
    b.create_order("W1", "VERIFY", "x", oid="o9")
    world.cycle(w)
    assert [o["oid"] for o in w.store.read()["queue"]] == ["o9"]


def test_op_ignores_reply_with_lower_lease(world, ct, clock):
    op = world.node(ct.Op, "OP")
    hid = "H1"
    with op.store.txn() as st:
        st["says"][hid] = {"text": "x", "kind": "CHAT", "state": "RELAY_ACCEPTED",
                           "reply": None}
    mk = lambda lease: ct.make_frame(world.key, "ORCH", "OP", "REPLY", {
        "re": hid, "text": "ok", "lease": lease}, fid="R%d" % lease)
    world.feed(op, other_lease(world, 2))
    world.feed(op, mk(1))
    assert op.store.read()["says"][hid]["state"] == "RELAY_ACCEPTED"
    world.feed(op, mk(2))
    assert op.store.read()["says"][hid]["state"] == "ORCH_CONFIRMED"


def test_run_orch_claims_then_serves(world, ct, clock):
    o = world.node(ct.Orch, "ORCH")
    o.run_orch("true", max_loops=1, lease_ttl=0)
    assert o.store.read()["lease_role"] == "holder"
    assert len(lease_frames(world)) == 1


def test_lease_ttl_flag_is_validated(world, ct, monkeypatch):
    o = world.node(ct.Orch, "ORCH")
    monkeypatch.setenv("CT_HOME", o.home)
    assert ct.main(["run-orch", "--cmd", "true", "--lease-ttl", "1"]) == 6
