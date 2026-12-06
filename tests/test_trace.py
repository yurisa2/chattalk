"""Full V3.2 paper trace, end to end over the mock relay.

ambiguous publish -> early ACK -> worker replacement -> HALT crash -> ORCH
restart -> RESUME -> post-resume ORDER ahead of delayed CANCEL ALL ->
--retry-id H99 idempotent reply.
"""
import pytest


def fresh_transport(world, ct):
    t = ct.Transport(world.cfg["server"], world.cfg["topic"])
    t.poll_mode, t.pub_timeout = True, 1
    return t


def test_v32_paper_trace(world, ct):
    relay = world.relay
    orch = world.node(ct.Orch, "ORCH")
    op = world.node(ct.Op, "OP")
    old = world.join_worker(orch, "W1", tag="w1-old")
    assert old.store.read()["gen"] == 1

    # 1. ambiguous publish: relay stores the ORDER, ORCH sees a timeout
    relay.faults.append({"kind": "timeout", "match": "|ORDER|"})
    o1 = orch.create_order("W1", "VERIFY", "read-only check")
    assert orch.store.read()["attempts"][o1]["state"] == ct.DISPATCHING
    assert relay.count("ORDER") == 1

    # 2. early ACK arrives while the attempt is still DISPATCHING
    code, order = old.next_order(timeout=3)
    assert code == 0
    orch.poll(1)
    assert orch.store.read()["attempts"][o1]["state"] == ct.CLAIMED

    # 3. worker replacement: new instance wins, old attempt ORPHANED
    new = world.node(ct.Worker, "W1", "w1-new")
    world.cycle(new, orch, new, old)
    f = orch.store.read()
    assert f["workers"]["W1"]["gen"] == 2
    assert f["attempts"][o1]["outcome"] == "ORPHANED"
    assert old.store.read()["state"] == "SUPERSEDED"
    assert new.store.read()["state"] == "ACTIVE" and new.store.read()["gen"] == 2

    # 4. HALT H99 commits, then ORCH crashes while publishing CANCEL ALL
    assert op.say("!halt", retry_id="H99", wait=0)["state"] == "RELAY_ACCEPTED"

    def crash(line):
        raise RuntimeError("simulated ORCH crash")

    orch.t.publish = crash
    with pytest.raises(RuntimeError):
        orch.poll(1)
    f = orch.store.read()
    assert f["halt_epoch"] == 1 and f["paused"] is True
    assert [x["wire"].split("|")[5] for x in f["pending_controls"]] == ["CANCEL", "REPLY"]
    assert relay.count("CANCEL") == 0
    first_reply_stored = f["control_outcomes"]["H99"]["wire"]

    # 5. ORCH restart: pending controls go out first, state is honoured
    orch2 = ct.Orch("ORCH", orch.home, fresh_transport(world, ct))
    assert orch2.store.read()["paused"] is True
    assert orch2.recover() is True
    tail = [x.split("|")[5] for x in relay.lines()][-2:]
    assert tail == ["CANCEL", "REPLY"]
    assert relay.lines("REPLY")[-1] == first_reply_stored
    with pytest.raises(ct.OrchError):
        orch2.create_order("W1", "VERIFY", "blocked while paused")

    # 6. RESUME, then a post-resume ORDER that overtakes the delayed CANCEL ALL
    assert op.say("!resume", retry_id="H100", wait=0)["state"] == "RELAY_ACCEPTED"
    orch2.poll(1)
    f = orch2.store.read()
    assert f["paused"] is False and f["halt_epoch"] == 1
    o2 = orch2.create_order("W1", "VERIFY", "after resume")
    assert ct.parse_wire(world.key, f"{orch2.store.read()['attempts'][o2]['wire']}"
                         ).body["halt_epoch"] == "1"
    seen = []
    real_handle = new.handle

    def spy(st, fr):
        seen.append(fr.type)
        return real_handle(st, fr)

    new.handle = spy
    assert new.store.read()["halt_epoch"] == 0     # CANCEL ALL(1) not yet seen
    relay.reverse = True                           # out-of-order delivery
    new.poll(1)
    relay.reverse = False
    assert seen.index("ORDER") < seen.index("CANCEL")
    s = new.store.read()
    assert s["halt_epoch"] == 1
    assert [o["oid"] for o in s["queue"]] == [o2]  # delayed CANCEL was a no-op

    # 7. --retry-id H99: idempotent, stored reply, no second HALT
    r = op.say("!halt", retry_id="H99", wait=0)
    assert r["state"] == "RELAY_ACCEPTED"
    orch2.poll(1)
    f = orch2.store.read()
    assert f["halt_epoch"] == 1 and f["paused"] is False
    assert relay.lines("REPLY")[-1] == first_reply_stored
    op.poll(1)
    assert op.store.read()["says"]["H99"]["state"] == "ORCH_CONFIRMED"
    assert relay.count("CANCEL") == 1
    code, order = new.next_order(timeout=3)
    assert code == 0 and order["oid"] == o2
