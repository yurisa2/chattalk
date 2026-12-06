import pytest

KEY = b"k" * 32


def raw(ct, body, ts=1700000000, typ="ORDER", fid="abc123"):
    head = "|".join(["CT1", str(ts), fid, "ORCH", "W1", typ, body])
    return head + "|" + ct.mac_of(KEY, head)


def test_roundtrip_and_selective_encoding(ct):
    text = "a|b;c=d%e\r\nf \u00e9"
    wire = ct.make_frame(KEY, "OP", "ORCH", "CHAT", {"text": text}, fid="x1")
    assert "\n" not in wire and wire.count("|") == 7
    body = wire.split("|")[6]
    assert body == "text=a%7Cb%3Bc%3Dd%25e%0D%0Af \u00e9"
    fr = ct.parse_wire(KEY, wire)
    assert fr.body["text"] == text and fr.type == "CHAT" and fr.frm == "OP"
    mac = wire.split("|")[7]
    assert len(mac) == 16 and mac == mac.lower()


def test_mac_checked_before_percent_decoding(ct):
    head = "|".join(["CT1", "1700000000", "id1", "ORCH", "W1", "ORDER", "a=%zz"])
    bad = head + "|" + "0" * 16
    with pytest.raises(ct.CodecError) as e:
        ct.parse_wire(KEY, bad)
    assert str(e.value) == "bad_mac"           # not malformed_percent
    with pytest.raises(ct.CodecError) as e:
        ct.parse_wire(KEY, raw(ct, "a=%zz"))   # valid mac, bad escape
    assert str(e.value) == "malformed_percent"


def test_mac_is_constant_time_compare(ct, monkeypatch):
    calls = []
    real = ct.hmac.compare_digest
    monkeypatch.setattr(ct.hmac, "compare_digest",
                        lambda a, b: calls.append(1) or real(a, b))
    ct.parse_wire(KEY, ct.make_frame(KEY, "OP", "ORCH", "CHAT", {"text": "x"}))
    assert calls


def test_uppercase_or_short_mac_rejected(ct):
    w = ct.make_frame(KEY, "OP", "ORCH", "CHAT", {"text": "x"})
    head, mac = w.rsplit("|", 1)
    for bad in (mac.upper() if mac.upper() != mac else "A" * 16, mac[:12]):
        with pytest.raises(ct.CodecError):
            ct.parse_wire(KEY, head + "|" + bad)


def test_duplicate_keys_and_malformed_pairs_rejected(ct):
    with pytest.raises(ct.CodecError) as e:
        ct.parse_wire(KEY, raw(ct, "a=1;a=2"))
    assert str(e.value) == "duplicate_key"
    for body in ("novalue", "a=1;;b=2", "A=1", "a=1=2"):
        with pytest.raises(ct.CodecError):
            ct.parse_wire(KEY, raw(ct, body))
    assert ct.parse_wire(KEY, raw(ct, "")).body == {}


def test_malformed_percent_variants(ct):
    for body in ("a=%", "a=%4", "a=%G1", "a=100%"):
        with pytest.raises(ct.CodecError):
            ct.parse_wire(KEY, raw(ct, body))
    with pytest.raises(ct.CodecError):
        ct.parse_wire(KEY, raw(ct, "a=%FF"))   # invalid utf-8


def test_wrong_key_and_shape(ct):
    w = ct.make_frame(KEY, "OP", "ORCH", "CHAT", {"text": "x"})
    with pytest.raises(ct.CodecError):
        ct.parse_wire(b"z" * 32, w)
    with pytest.raises(ct.CodecError):
        ct.parse_wire(KEY, w + "|extra")


def test_size_limits(ct):
    ct.make_frame(KEY, "ORCH", "W1", "ORDER", {"focus": "x" * 1300})
    with pytest.raises(ct.FrameTooLarge):
        ct.make_frame(KEY, "ORCH", "W1", "ORDER", {"focus": "x" * 1500})
    ct.make_frame(KEY, "OP", "ORCH", "CHAT", {"text": "x" * 3300})
    with pytest.raises(ct.FrameTooLarge):
        ct.make_frame(KEY, "OP", "ORCH", "CHAT", {"text": "x" * 3600})
    # a parser also enforces the limit once the mac is proven
    head = "|".join(["CT1", "1", "i", "ORCH", "W1", "ORDER", "a=" + "x" * 1600])
    with pytest.raises(ct.FrameTooLarge):
        ct.parse_wire(KEY, head + "|" + ct.mac_of(KEY, head))


def test_multipart_split_and_reassembly_out_of_order(ct):
    text = "".join(chr(97 + i % 26) for i in range(9000)) + "|;=%"
    wires = ct.build_text_frames(KEY, "OP", "ORCH", "CHAT", text, "H1",
                                 {"hid": "H1"})
    assert 2 <= len(wires) <= 8
    frames = [ct.parse_wire(KEY, w) for w in wires]
    gids = set(f.body["gid"] for f in frames)
    assert len(gids) == 1 and len(next(iter(gids))) == 6
    n = len(wires)
    assert [f.body["part"] for f in frames] == ["%d/%d" % (k, n)
                                                for k in range(1, n + 1)]
    mp = {}
    done = None
    for f in reversed(frames):               # out of order
        assert done is None
        done = ct.mp_add(mp, f, 100.0)
    body, got = done
    assert got == text and body["hid"] == "H1" and mp == {}


def test_multipart_too_big_for_eight_parts(ct):
    with pytest.raises(ct.FrameTooLarge):
        ct.build_text_frames(KEY, "OP", "ORCH", "CHAT", "x" * 40000, "H1")


def test_multipart_expiry_after_60s(ct):
    wires = ct.build_text_frames(KEY, "OP", "ORCH", "CHAT", "y" * 6000, "H2")
    f = [ct.parse_wire(KEY, w) for w in wires]
    mp = {}
    assert ct.mp_add(mp, f[0], 1000.0) is None
    assert ct.mp_expire(mp, 1059.0) == []
    expired = ct.mp_expire(mp, 1061.0)
    assert len(expired) == 1 and mp == {}
    # a late part after expiry starts a fresh, still incomplete, buffer
    assert ct.mp_add(mp, f[1], 1062.0) is None or len(f) == 1


def test_multipart_incomplete_event_on_orch(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    wires = ct.build_text_frames(world.key, "OP", "ORCH", "CHAT", "z" * 6000,
                                 "H3", {"hid": "H3"})
    world.feed(orch, wires[0])
    clock.advance(61)
    orch.housekeeping()
    ev = orch.store.read()["events"]
    assert [e["event"] for e in ev] == ["multipart_incomplete"]
    assert orch.store.read()["mp"] == {}


def test_multipart_complete_event_on_orch(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    text = "q" * 6000
    for w in ct.build_text_frames(world.key, "OP", "ORCH", "CHAT", text, "H4",
                                  {"hid": "H4"}):
        world.feed(orch, w)
    ev = orch.store.read()["events"]
    assert ev[0]["event"] == "CHAT" and ev[0]["text"] == text and ev[0]["re"] == "H4"
