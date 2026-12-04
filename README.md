# 19lou-items

The seeder half of a two-stage ArchiveTeam-style project for 19lou.com.
[`19lou-grab`](https://github.com/snavorious/19lou-grab)'s `pipeline.py` is
stage two: it consumes `thread:<fid>:<tid>` items a tracker hands it.
This is stage one.

## Discovery vector -- and its honest limits

19lou has no single authoritative board directory this seeder could walk
end to end. The closest thing, `/board/list`, is confirmed live to be a
rotating "trending circles" sample page, not a complete list. Forum ids
(fid) also span two incompatible numbering eras: small ids like 9, 19,
44, 125, 269 from the original mid-2000s board structure, and much larger
ids like 464778/464900 from a later, unrelated system -- not a single
sweepable range the way this warrior family's flat-id-space seeders
(tieba-items, bowlroll-items) can rely on.

So this seeder does what `ogauploader-items` (this warrior family's own
precedent for "no authoritative id list exists") does: discover forum ids
from real pages confirmed to link to them (the homepage plus the
home./ent./love. topic-subdomain homepages), and openly document this as
a best-effort SAMPLE of boards, not a claim of completeness. `--boards`
lets an operator add more known forum ids directly (found by hand while
browsing, or from a future improvement to discovery) without needing them
rediscovered from a page every run.

For each known forum id, this walks that board's own paginated thread
listing (`forum-<fid>-<page>.html`) to completion -- confirmed live this
part IS exhaustive (stops only once a page contributes zero new thread
ids), not a sample, once a forum id is known at all.

```
python3 lou19_items.py --survey
python3 lou19_items.py --out items.txt --state state.json
python3 lou19_items.py --out items.txt --state state.json --boards 72 269 125
```

`--state` tracks which forums have already been fully walked.
`--no-discover` skips seed-page discovery entirely (useful with
`--boards` alone, e.g. in automated test runs or when an operator has
their own curated forum-id list).

## A real bug found and fixed here

`lou19core.http_get()` returns a 3-tuple (`status, headers, body`); this
seeder's first draft unpacked it as a 2-tuple everywhere, which would
have crashed on every single live fetch (`too many values to unpack`) --
not caught by the unit tests, since those mocked `http_get` at the
(wrong) 2-tuple shape the buggy code itself expected. Caught on the very
first live run and fixed immediately, with the test mocks corrected to
match the real signature.

## What this is not

A crawler that discovers every board 19lou.com has ever had -- that's not
something this script can do without an authoritative directory that
doesn't exist. `--boards` is how an operator extends real coverage beyond
what seed-page discovery alone can find.
