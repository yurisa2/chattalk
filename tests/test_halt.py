def setup(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    world.feed(orch, world.hello("W1", "1700000000000-aaaa", ts=int(clock.t)))
    return orch


def test_halt_commits_atomically_and_cancels_everything(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    orch.create_order("W1", "VERIFY", "b", oid="B", deps=["A"])
    world.feed(orch, world.control("halt", "H1", ts=int(clock.t)))
    f = orch.store.read()
    assert f["halt_epoch"] == 1 and f["paused"] is True
    assert all(a["state"] == ct.TERMINAL and a["outcome"] == "CANCELLED"
               for a in f["attempts"].values())
    kinds = [x["wire"].split("|")[5] for x in f["pending_controls"]]
    assert "CANCEL" in kinds and "REPLY" in kinds
    cancel = [x for x in f["pending_controls"] if x["wire"].split("|")[5] == "CANCEL"][0]
    fr = ct.parse_wire(orch.key, cancel["wire"])
    assert fr.body == {"scope": "ALL", "halt_epoch": "1"} and fr.to == "*"
    assert "H1" in f["control_outcomes"]


def test_unpublished_dispatching_is_cancelled_never_published(world, ct, clock):
    orch = setup(world, ct, clock)
    world.relay.faults.append({"kind": "500", "match": "|ORDER|"})
    orch.create_order("W1", "VERIFY", "a", oid="A")
    assert orch.store.read()["attempts"]["A"]["state"] == ct.DISPATCHING
    world.feed(orch, world.control("halt", "H1", ts=int(clock.t)))
    orch.flush()
    assert world.relay.count("ORDER") == 0
    assert world.relay.count("CANCEL") == 1


def test_control_retry_checks_outcomes_before_freshness_and_seen(world, ct, clock):
    orch = setup(world, ct, clock)
    world.feed(orch, world.control("halt", "H9", ts=int(clock.t)))
    orch.flush()
    assert orch.store.read()["halt_epoch"] == 1
    reply1 = world.relay.lines("REPLY")[0]
    clock.advance(500)                                   # now far outside +-120 s
    world.feed(orch, world.control("halt", "H9", ts=int(clock.t) - 500))
    world.feed(orch, world.control("halt", "H9", ts=int(clock.t)))
    f = orch.store.read()
    assert f["halt_epoch"] == 1                          # not re-applied
    orch.flush()
    assert world.relay.lines("REPLY")[-1] == reply1      # stored reply re-sent


def test_stale_new_control_is_dropped(world, ct, clock):
    orch = setup(world, ct, clock)
    world.feed(orch, world.control("halt", "H2", ts=int(clock.t) - 500))
    f = orch.store.read()
    assert f["halt_epoch"] == 0 and f["paused"] is False
    assert [e["event"] for e in f["events"]][-1] == "stale_control"


def test_resume_and_orders_blocked_while_paused(world, ct, clock):
    import pytest
    orch = setup(world, ct, clock)
    world.feed(orch, world.control("halt", "H1", ts=int(clock.t)))
    with pytest.raises(ct.OrchError) as e:
        orch.create_order("W1", "VERIFY", "x")
    assert e.value.code == "PAUSED"
    world.feed(orch, world.control("resume", "H2", ts=int(clock.t)))
    f = orch.store.read()
    assert f["paused"] is False and f["halt_epoch"] == 1
    oid = orch.create_order("W1", "VERIFY", "x")
    wire = orch.store.read()["attempts"][oid]["wire"]
    assert ct.parse_wire(orch.key, wire).body["halt_epoch"] == "1"


def test_status_reply_text(world, ct, clock):
    orch = setup(world, ct, clock)
    world.feed(orch, world.control("status", "S1", ts=int(clock.t)))
    reply = orch.store.read()["control_outcomes"]["S1"]["wire"]
    body = ct.parse_wire(orch.key, reply).body
    assert body["re"] == "S1" and "paused=false" in body["text"] and "W1:gen1" in body["text"]


def join_active(world, ct, orch):
    w = world.join_worker(orch)
    return w


def test_worker_order_with_higher_epoch_beats_delayed_cancel_all(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = join_active(world, ct, orch)
    st = w.store.read()
    inst = st["inst"]

    def order(oid, epoch):
        return ct.make_frame(world.key, "ORCH", "W1", "ORDER", {
            "task": "VERIFY", "focus": "", "target_inst": inst, "target_gen": 1,
            "halt_epoch": epoch}, fid=oid)

    world.feed(w, order("old1", 0))
    world.feed(w, order("old2", 0))
    assert [o["oid"] for o in w.store.read()["queue"]] == ["old1", "old2"]
    world.feed(w, order("new1", 1))                      # arrives before CANCEL
    s = w.store.read()
    assert s["halt_epoch"] == 1
    assert [o["oid"] for o in s["queue"]] == ["new1"]    # older work cancelled
    cancel = ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                           {"scope": "ALL", "halt_epoch": 1})
    world.feed(w, cancel)                                # delayed: a no-op
    s = w.store.read()
    assert [o["oid"] for o in s["queue"]] == ["new1"] and s["halt_epoch"] == 1
    world.feed(w, order("stale", 0))                     # stale epoch ignored
    assert [o["oid"] for o in w.store.read()["queue"]] == ["new1"]
    world.feed(w, ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                                {"scope": "ALL", "halt_epoch": 2}))
    s = w.store.read()
    assert s["queue"] == [] and s["halt_epoch"] == 2


def test_worker_cancel_all_kills_active_interactive(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = join_active(world, ct, orch)
    orch.create_order("W1", "VERIFY", "x")
    code, d = w.next_order(timeout=3)
    assert code == 0 and w.store.read()["active"]
    world.feed(w, ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                                {"scope": "ALL", "halt_epoch": 1}))
    assert w.store.read()["active"] is None


def test_pending_controls_published_first_on_restart(world, ct, clock):
    import pytest
    orch = setup(world, ct, clock)
    world.feed(orch, world.control("halt", "H1", ts=int(clock.t)))
    kinds = [x["wire"].split("|")[5] for x in orch.store.read()["pending_controls"]]
    again = ct.Orch("ORCH", orch.home, orch.t)
    assert again.store.read()["paused"] is True
    assert again.recover() is True
    assert [x.split("|")[5] for x in world.relay.lines()] == kinds
