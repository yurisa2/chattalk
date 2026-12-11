import json

import pytest

INST = "1700000000000-aaaa"


def setup(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    world.feed(orch, world.hello("W1", INST, ts=int(clock.t)))
    return orch


def human(orch, mid, text, when, title=""):
    """What the poll loop does for a plain line."""
    with orch.store.txn() as st:
        orch.handle_human(st, mid, text, {"time": when, "title": title,
                                          "tags": [], "human": True})


def events(orch):
    return [e for e in orch.store.read()["events"] if e["event"] == "HUMAN"]


# ---- transport ------------------------------------------------------------------
def test_stream_gives_time_title_and_tags(world, ct):
    world.relay.post_human("hi", title="T", tags="ct-mirror, x")
    world.relay.post_human("plain")
    t = world.node(ct.Orch, "ORCH").t
    got = list(t.stream(None, 3))
    assert got[0][1:] == ("hi", {"time": got[0][2]["time"], "title": "T",
                                 "tags": ["ct-mirror", "x"], "human": False})
    assert got[1][2]["human"] is True and got[1][2]["tags"] == []


def test_signed_lines_are_not_human(world, ct):
    w = world.node(ct.Worker, "W1")
    w.tick()
    t = world.node(ct.Orch, "ORCH").t
    assert [m[2]["human"] for m in t.stream(None, 3)] == [False]


def test_split_plain_parts_start_with_marker_and_fit(ct):
    text = "x" * 9000
    parts = ct.split_plain(text, 4096)
    assert len(parts) == 3
    assert [p[:6] for p in parts] == ["(1/3) ", "(2/3) ", "(3/3) "]
    assert all(len(p.encode()) <= 4096 for p in parts)
    assert "".join(p[6:] for p in parts) == text
    assert ct.split_plain("short", 4096) == ["short"]


def test_split_plain_counts_bytes_not_characters(ct):
    parts = ct.split_plain("é" * 3000, 4096)
    assert all(len(p.encode()) <= 4096 for p in parts) and len(parts) == 2


def test_publish_plain_sends_title_tag_and_no_base64(world, ct):
    n = world.node(ct.Worker, "W1")
    n.t.b64 = True
    n.publish_plain("hello there")
    assert world.relay.plain() == [("hello there", "W1 (worker)", ["ct-mirror"])]


def test_publish_plain_splits_at_the_relay_limit(world, ct):
    n = world.node(ct.Orch, "ORCH")
    n.t.plain_max = 200
    n.publish_plain("word " * 90)
    got = world.relay.plain()
    assert len(got) == 3 and got[0][0].startswith("(1/3) ")
    assert all(g[1] == "ORCH (orchestrator)" and len(g[0].encode()) <= 200 for g in got)


def test_publish_plain_refuses_the_key(world, ct):
    n = world.node(ct.Worker, "W1")
    with pytest.raises(ct.CtError) as e:
        n.publish_plain("my key is " + world.cfg["key"])
    assert e.value.code == "SECRET_IN_TEXT" and world.relay.plain() == []


def test_publish_plain_403_is_reported_and_not_retried(world, ct):
    n = world.node(ct.Worker, "W1")
    world.relay.faults.append({"kind": "403"})
    with pytest.raises(ct.PublishRejected) as e:
        n.publish_plain("blocked text")
    assert e.value.http == 403
    assert len(world.relay.post_headers) == 1 and world.relay.plain() == []


# ---- detection and addressing ---------------------------------------------------
def test_poll_turns_a_plain_line_into_a_human_event_once(world, ct, clock):
    orch = setup(world, ct, clock)
    world.relay.post_human("who is running what", title="me",
                           when=int(clock.t))
    world.relay.post_human("I am a reply", tags="ct-mirror", when=int(clock.t))
    orch.poll(1)
    orch.poll(1)
    ev = events(orch)
    assert len(ev) == 1
    assert ev[0]["text"] == "who is running what" and ev[0]["title"] == "me"
    assert ev[0]["id"] == "m000001" and ev[0]["to"] == "ORCH"


def test_same_relay_id_is_handled_once(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "x1", "hello", int(clock.t))
    human(orch, "x1", "hello", int(clock.t))
    assert len(events(orch)) == 1


def test_bad_signature_lines_are_still_dropped(world, ct, clock):
    orch = setup(world, ct, clock)
    world.relay.post_human("CT1|1|a|W1|ORCH|CHAT|text=x|0000000000000000")
    orch.poll(1)
    assert events(orch) == []


def test_parse_address(ct):
    assert ct.parse_address("@codex what?") == ("CODEX", "what?")
    assert ct.parse_address("@ALL: stop") == ("ALL", "stop")
    assert ct.parse_address("hello @codex") == (None, "hello @codex")
    assert ct.parse_address("@x hi") == (None, "@x hi")


def test_at_worker_goes_to_that_worker_only(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "a1", "@w1 what are you doing?", int(clock.t))
    assert events(orch) == [] and orch.store.read()["plain_outbox"] == []


def test_at_all_and_at_orch_and_plain_reach_orch(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "a1", "@ALL stop and report", int(clock.t))
    human(orch, "a2", "@orch hello", int(clock.t))
    human(orch, "a3", "no address", int(clock.t))
    human(orch, "a4", "y" * 5000, int(clock.t))
    ev = events(orch)
    assert [e["to"] for e in ev] == ["ALL", "ORCH", "ORCH", "ORCH"]
    assert len(ev[3]["text"]) == 4000


def test_unknown_name_gets_a_reply_listing_joined_agents(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "a1", "@CODX hello", int(clock.t))
    assert events(orch) == []
    orch.flush()
    assert world.relay.plain() == [(
        "No agent named CODX. Agents here: W1.", "ORCH (orchestrator)", ["ct-mirror"])]


# ---- plain controls ---------------------------------------------------------------
def test_plain_halt_resume_status_help_use_plain_words(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "c1", "!halt", int(clock.t))
    f = orch.store.read()
    assert f["paused"] is True and f["halt_epoch"] == 1
    human(orch, "c2", "!status", int(clock.t))
    human(orch, "c3", "!resume", int(clock.t))
    human(orch, "c4", "!help", int(clock.t))
    assert orch.store.read()["paused"] is False
    orch.flush()
    texts = [p[0] for p in world.relay.plain()]
    assert texts[0] == "Halted. Send !resume to continue."
    assert texts[1] == "Halted. Agents here: W1. Orders: none."
    assert texts[2] == "Resumed."
    assert "!status" in texts[3] and "@NAME" in texts[3] and "@ALL" in texts[3]
    assert not any("halt_epoch" in t for t in texts)
    assert events(orch) == []
    assert world.relay.count("CANCEL") == 1


def test_plain_control_repeat_is_a_noop(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "c1", "!halt", int(clock.t))
    human(orch, "c1", "!halt", int(clock.t))
    assert orch.store.read()["halt_epoch"] == 1


def test_old_plain_control_is_ignored_with_a_reply(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "c1", "!halt", int(clock.t) - 600)
    assert orch.store.read()["halt_epoch"] == 0
    orch.flush()
    assert "more than 2 minutes old" in world.relay.plain()[0][0]


def test_plain_control_without_relay_time_is_ignored(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "c1", "!halt", None)
    assert orch.store.read()["halt_epoch"] == 0


def test_standby_orch_ignores_human_lines(world, ct, clock):
    orch = setup(world, ct, clock)
    with orch.store.txn() as st:
        st["lease_role"] = "standby"
    human(orch, "c1", "!halt", int(clock.t))
    human(orch, "c2", "hello", int(clock.t))
    f = orch.store.read()
    assert f["halt_epoch"] == 0 and events(orch) == [] and f["plain_outbox"] == []


def test_dropped_plain_reply_is_noted_not_retried(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "c1", "!help", int(clock.t))
    world.relay.faults.append({"kind": "403", "match": "Commands:"})
    orch.flush()
    f = orch.store.read()
    assert f["plain_outbox"] == [] and "dropped" in f["notes"][-1]
    assert world.relay.plain() == []


def test_server_error_keeps_the_plain_reply(world, ct, clock):
    orch = setup(world, ct, clock)
    human(orch, "c1", "!help", int(clock.t))
    world.relay.faults.append({"kind": "500", "match": "Commands:"})
    orch.flush()
    assert len(orch.store.read()["plain_outbox"]) == 1
    orch.flush()
    assert len(world.relay.plain()) == 1


def test_human_is_a_default_wake_event(ct):
    assert "HUMAN" in ct.WAKE_ON


def test_run_orch_starts_one_turn_for_a_human_line(world, ct, clock, tmp_path):
    orch = setup(world, ct, clock)
    marker = tmp_path / "ev"
    human(orch, "a1", "who is running what", int(clock.t))
    orch.run_orch('printf %%s "$CT_EVENTS_JSON" > %s' % marker, max_loops=1,
                  lease_ttl=0)
    import time as _t
    for _ in range(50):
        if marker.exists() and marker.read_text():
            break
        _t.sleep(0.1)
    assert "HUMAN" in [e["event"] for e in json.loads(marker.read_text())]
    assert "reply --name ORCH" in orch.turn_prompt([])


# ---- workers ----------------------------------------------------------------------
def start_worker(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    return orch, w


def test_human_line_comes_after_done_and_before_next_order(world, ct):
    orch, w = start_worker(world, ct)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    orch.create_order("W1", "VERIFY", "b", oid="B")
    world.cycle(w)
    code, o = w.next_order(timeout=0)
    assert code == 0 and o["oid"] == "A"
    world.relay.post_human("@w1 status?", title="me")
    w.poll(1)
    assert w.store.read()["human_inbox"][0]["text"] == "status?"
    code, o = w.next_order(timeout=0)          # order A still open: no human line
    assert code == 0 and o["kind"] == "active_order"
    assert w.finish("RESULT", {"verdict": "OK"})
    code, h = w.next_order(timeout=0)
    assert code == 7
    assert h["kind"] == "human" and h["text"] == "status?" and h["to"] == "W1"
    code, o = w.next_order(timeout=0)
    assert code == 0 and o["oid"] == "B"


def test_human_line_for_someone_else_is_ignored_and_all_is_kept(world, ct):
    orch, w = start_worker(world, ct)
    world.relay.post_human("@QWEN hello")
    world.relay.post_human("no address")
    world.relay.post_human("@ALL report please")
    w.poll(1)
    inbox = w.store.read()["human_inbox"]
    assert [h["text"] for h in inbox] == ["report please"]


def test_old_worker_state_without_inbox_still_works(world, ct):
    orch, w = start_worker(world, ct)
    with w.store.txn() as st:
        del st["human_inbox"]
        del st["plain_outbox"]
    assert w.next_order(timeout=0)[0] == 2
    world.relay.post_human("@W1 hi")
    w.poll(1)
    assert w.next_order(timeout=0)[0] == 7


def test_run_worker_answers_a_human_line_with_reply(world, ct, tmp_path):
    orch, w = start_worker(world, ct)
    world.relay.post_human("@W1 which repo?")
    w.poll(1)
    cmd = 'echo thinking; echo "REPLY=I checked $CT_HUMAN_TEXT"'
    w.run_worker(cmd, max_loops=1)
    assert world.relay.plain()[-1] == ("I checked which repo?", "W1 (worker)",
                                       ["ct-mirror"])
    assert w.store.read()["human_inbox"] == []


def test_run_worker_without_reply_line_says_so(world, ct):
    orch, w = start_worker(world, ct)
    world.relay.post_human("@W1 hi")
    w.poll(1)
    w.run_worker("echo no marker", max_loops=1)
    assert world.relay.plain()[-1][0] == "I could not answer that."
