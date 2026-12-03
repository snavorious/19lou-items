import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, os.pardir)
sys.path.insert(0, ROOT)

_stub = types.ModuleType("lou19core")
_stub.BOARD_URL_FMT = "https://www.19lou.com/forum-%s-%d.html"
_stub.http_get = lambda url, log=print: (200, {}, b"")
_stub.discover_forum_ids = lambda body: []
_stub.discover_thread_ids = lambda body, fid: []
sys.modules.setdefault("lou19core", _stub)

import lou19_items as I                                      # noqa: E402


def test_discover_seed_forum_ids_aggregates_across_pages(monkeypatch):
    page_ids = {
        "https://www.19lou.com/": [269, 125],
        "https://home.19lou.com/": [72],
        "https://ent.19lou.com/": [125, 269],
        "https://love.19lou.com/": [],
    }

    def fake_http_get(url, log=print):
        return 200, {}, url.encode()

    def fake_discover(body):
        return page_ids[body.decode()]

    monkeypatch.setattr(I.lou19core, "http_get", fake_http_get)
    monkeypatch.setattr(I.lou19core, "discover_forum_ids", fake_discover)
    assert I.discover_seed_forum_ids() == [72, 125, 269]


def test_discover_seed_forum_ids_skips_a_failed_page(monkeypatch):
    def fake_http_get(url, log=print):
        if "ent" in url:
            raise OSError("timeout")
        return 200, {}, url.encode()

    monkeypatch.setattr(I.lou19core, "http_get", fake_http_get)
    monkeypatch.setattr(I.lou19core, "discover_forum_ids",
                        lambda body: [269] if b"www" in body else [])
    ids = I.discover_seed_forum_ids()
    assert ids == [269]


def test_discover_thread_ids_for_forum_paginates_to_completion(monkeypatch):
    pages = {
        1: [1, 2, 3],
        2: [4, 5],
        3: [],   # no new ids -> stop
    }
    calls = []

    def fake_http_get(url, log=print):
        calls.append(url)
        return 200, {}, b"x"

    def fake_discover(body, fid):
        page = len(calls)
        return pages[page]

    monkeypatch.setattr(I.lou19core, "http_get", fake_http_get)
    monkeypatch.setattr(I.lou19core, "discover_thread_ids", fake_discover)
    tids = I.discover_thread_ids_for_forum(269, delay=0)
    assert tids == [1, 2, 3, 4, 5]
    assert len(calls) == 3


def test_discover_thread_ids_for_forum_stops_on_non_200(monkeypatch):
    monkeypatch.setattr(I.lou19core, "http_get", lambda url, log=print: (404, {}, b""))
    tids = I.discover_thread_ids_for_forum(269, delay=0)
    assert tids == []


def test_main_writes_items_and_marks_forum_done(monkeypatch, tmp_path):
    monkeypatch.setattr(I, "discover_thread_ids_for_forum",
                        lambda fid, delay=1.0, log=print: [10, 20])
    out_path = str(tmp_path / "out.txt")
    state_path = str(tmp_path / "state.json")
    rc = I.main(["--boards", "269", "--no-discover",
                "--out", out_path, "--state", state_path, "--quiet"])
    assert rc == 0
    with open(out_path) as fh:
        assert fh.read().splitlines() == ["thread:269:10", "thread:269:20"]
    state = I.load_state(state_path)
    assert state["done_forums"] == [269]


def test_main_skips_already_done_forum_unless_refresh(monkeypatch, tmp_path):
    calls = []

    def fake_discover(fid, delay=1.0, log=print):
        calls.append(fid)
        return [1]

    monkeypatch.setattr(I, "discover_thread_ids_for_forum", fake_discover)
    out_path = str(tmp_path / "out.txt")
    state_path = str(tmp_path / "state.json")
    I.save_state(state_path, {"done_forums": [269], "known_forums": [269]})

    rc = I.main(["--boards", "269", "125", "--no-discover",
                "--out", out_path, "--state", state_path, "--quiet"])
    assert rc == 0
    assert calls == [125]

    calls.clear()
    rc = I.main(["--boards", "269", "125", "--no-discover", "--refresh",
                "--out", out_path, "--state", state_path, "--quiet"])
    assert rc == 0
    assert calls == [125, 269]


def test_main_no_discover_without_boards_does_nothing(tmp_path):
    out_path = str(tmp_path / "out.txt")
    rc = I.main(["--no-discover", "--out", out_path, "--quiet"])
    assert rc == 0
    assert not os.path.exists(out_path)


def test_survey_writes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(I, "discover_thread_ids_for_forum",
                        lambda fid, delay=1.0, log=print: [1, 2, 3])
    out_path = str(tmp_path / "out.txt")
    state_path = str(tmp_path / "state.json")
    rc = I.main(["--boards", "269", "--no-discover", "--survey",
                "--out", out_path, "--state", state_path, "--quiet"])
    assert rc == 0
    assert not os.path.exists(out_path)
    assert not os.path.exists(state_path)
