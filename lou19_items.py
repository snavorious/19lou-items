#!/usr/bin/env python3
"""lou19_items.py - the seeder half of a two-stage ArchiveTeam project.

`19lou-grab`'s `pipeline.py` is stage two: it consumes `thread:<fid>:
<tid>` items a tracker hands it. This is stage one.

Discovery vector, and its honest limits: 19lou.com has no single,
authoritative board directory this seeder could walk end to end (the
closest thing, `/board/list`, is a "trending circles" page showing a
rotating sample, not a complete list -- confirmed live). Forum ids (fid)
also span two eras with very different numbering (small ids like 9, 19,
44, 125, 269 from the original mid-2000s board structure; much larger ids
like 464778/464900 from a later, unrelated system) -- not a single
sweepable range the way this warrior family's other flat-id-space seeders
(tieba-items, bowlroll-items) can rely on.

So this seeder does what `ogauploader-items` (this warrior family's own
precedent for "no authoritative id list exists") does: discover forum ids
from real pages known to link to them (the homepage and the home./ent./
love. topic-subdomain homepages, each surfacing a different slice of
current threads), and openly document that this is a best-effort SAMPLE
of boards, not a claim of completeness. `--boards` lets an operator add
more known fid values directly (e.g. found by hand while browsing) without
needing to be rediscovered from a page every run.

For each known forum id, this walks that board's own paginated thread
listing (`forum-<fid>-<page>.html`) to completion -- THAT part is a
complete sweep of every thread the board itself still lists, not a
sample, once a forum id is known at all.

Examples:
  python3 lou19_items.py --survey
  python3 lou19_items.py --out items.txt --state state.json
  python3 lou19_items.py --out items.txt --state state.json --boards 72 269 125
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GRAB_DIR = os.path.join(HERE, os.pardir, "19lou-grab")
if os.path.isdir(GRAB_DIR):
    sys.path.insert(0, GRAB_DIR)
try:
    import lou19core
except ImportError:
    lou19core = None

SEED_PAGES = [
    "https://www.19lou.com/",
    "https://home.19lou.com/",
    "https://ent.19lou.com/",
    "https://love.19lou.com/",
]
MAX_BOARD_PAGES = 2000   # safety cap; a real board's own pagination still
                        # ends long before this in practice


def discover_seed_forum_ids(log=print):
    """Forum ids referenced by thread links on a handful of known entry
    pages -- a best-effort sample, not a complete directory (see module
    docstring)."""
    found = set()
    for url in SEED_PAGES:
        try:
            status, _headers, body = lou19core.http_get(url, log=log)
        except Exception as exc:
            log("  could not fetch seed page %s: %s" % (url, exc))
            continue
        if status != 200:
            log("  seed page %s: HTTP %d" % (url, status))
            continue
        ids = lou19core.discover_forum_ids(body)
        log("  %s: %d forum id(s)" % (url, len(ids)))
        found.update(ids)
    return sorted(found)


def discover_thread_ids_for_forum(fid, delay=1.0, log=print):
    """Every thread id a forum's own paginated listing still shows,
    walked to completion (not a sample -- see module docstring)."""
    seen = set()
    page = 1
    while page <= MAX_BOARD_PAGES:
        url = lou19core.BOARD_URL_FMT % (fid, page)
        try:
            status, _headers, body = lou19core.http_get(url, log=log)
        except Exception as exc:
            log("  forum %s page %d: %s, stopping" % (fid, page, exc))
            break
        if status != 200:
            log("  forum %s page %d: HTTP %d, stopping" % (fid, page, status))
            break
        ids = set(lou19core.discover_thread_ids(body, fid))
        new = ids - seen
        if not new:
            break
        seen |= new
        log("  forum %s page %d: %d thread(s), %d new" % (fid, page, len(ids), len(new)))
        page += 1
        time.sleep(delay)
    return sorted(seen)


def load_state(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {"done_forums": [], "known_forums": []}


def save_state(path, state):
    if not path:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="append thread:<fid>:<tid> lines here")
    ap.add_argument("--state", help="JSON state file tracking which forums "
                    "have already been fully walked")
    ap.add_argument("--boards", nargs="+", type=int,
                    help="forum ids to walk directly, skipping seed-page "
                    "discovery (can be combined with discovered ones)")
    ap.add_argument("--no-discover", action="store_true",
                    help="skip seed-page forum discovery; only use --boards")
    ap.add_argument("--refresh", action="store_true",
                    help="re-walk every forum even if already in --state")
    ap.add_argument("--delay", type=float, default=1.0,
                    help="seconds between board-listing page fetches")
    ap.add_argument("--survey", action="store_true",
                    help="report discovered forum ids and thread counts, "
                    "write nothing")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    if lou19core is None:
        print("error: could not import lou19core -- run from beside a "
              "checked-out 19lou-grab, or set PYTHONPATH", file=sys.stderr)
        return 1

    log = (lambda *a: None) if args.quiet else (lambda m: print(m, file=sys.stderr))

    forum_ids = set(args.boards or [])
    if not args.no_discover:
        log("discovering forum ids from seed pages...")
        forum_ids.update(discover_seed_forum_ids(log=log))
    if not forum_ids:
        log("no forum ids to walk (discovery found none, and no --boards given)")
        return 0
    log("forum ids to consider: %s" % sorted(forum_ids))

    state = load_state(args.state) if not args.survey else \
        {"done_forums": [], "known_forums": []}
    done = set(state["done_forums"])
    known_forums = sorted(set(state.get("known_forums", [])) | forum_ids)

    new_items = []
    for fid in sorted(forum_ids):
        if not args.refresh and fid in done:
            log("skip (already fully walked): forum %d" % fid)
            continue
        log("walking forum %d" % fid)
        tids = discover_thread_ids_for_forum(fid, delay=args.delay, log=log)
        log("  forum %d: %d thread(s) total" % (fid, len(tids)))
        if args.survey:
            continue
        for tid in tids:
            new_items.append("thread:%d:%d" % (fid, tid))
        done.add(fid)

    if args.survey:
        return 0

    if args.out and new_items:
        with open(args.out, "a", encoding="utf-8") as fh:
            for item in new_items:
                fh.write(item + "\n")

    state["done_forums"] = sorted(done)
    state["known_forums"] = known_forums
    save_state(args.state, state)
    log("seeded %d item(s) across %d forum(s)" % (len(new_items), len(forum_ids)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
