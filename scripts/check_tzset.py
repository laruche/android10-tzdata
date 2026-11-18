#!/usr/bin/env python3
"""Validate a built set and print a Markdown report (used as release notes).

Usage: check_tzset.py <set dir> [previous set dir]

Checks: version files, tzdata header/index, every zone readable, ICU package present.
Report: watched zones' next transitions, and the zones whose UTC offsets change
between now and +10 years compared with the previous set.
"""
import datetime as dt
import io
import os
import struct
import sys
import zoneinfo

WATCH = ["Africa/Casablanca", "Africa/El_Aaiun"]
FORMAT = "003.001"
DAY = dt.timedelta(days=1)


def load(path):
    d = open(os.path.join(path, "tzdata"), "rb").read()
    assert d[:6] == b"tzdata", "bad tzdata header"
    io_, do, fo = struct.unpack(">iii", d[12:24])
    zones = {}
    for i in range((do - io_) // 52):
        e = d[io_ + i * 52:io_ + (i + 1) * 52]
        start, length, _ = struct.unpack(">iii", e[40:])
        zones[e[:40].rstrip(b"\0").decode()] = d[do + start:do + start + length]
    names = list(zones)
    assert names == sorted(names, key=str.encode), "index not sorted"
    return d[6:12].rstrip(b"\0").decode(), zones


def offsets(blob, start, years, step=dt.timedelta(hours=1)):
    z = zoneinfo.ZoneInfo.from_file(io.BytesIO(blob))
    t, out, prev = start, [], None
    end = start + dt.timedelta(days=365 * years)
    while t < end:
        off = t.astimezone(z).utcoffset()
        if off != prev:
            out.append((t, off))
            prev = off
        t += step
    return out


def fmt(off):
    m = int(off.total_seconds() // 60)
    return f"UTC{'+' if m >= 0 else '-'}{abs(m) // 60:02d}:{abs(m) % 60:02d}"


def main():
    path = sys.argv[1]
    version, zones = load(path)
    for vf in ("tz_version", "distro_version"):
        content = open(os.path.join(path, vf)).read()
        assert content == f"{FORMAT}|{version}|001", f"bad {vf}: {content!r}"
    assert os.path.getsize(os.path.join(path, "icu", "icu_tzdata.dat")) > 100_000, "ICU package too small"
    for name, blob in zones.items():
        zoneinfo.ZoneInfo.from_file(io.BytesIO(blob))

    now = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
    print(f"## IANA {version} — Android 10 time zone update set\n")
    print(f"{len(zones)} zones. Format `{FORMAT}`.\n")
    print("### Watched zones (next 3 years)\n")
    for w in WATCH:
        steps = offsets(zones[w], now, 3)
        desc = ", then ".join(f"{fmt(o)} from {t:%Y-%m-%d %H:%M} UTC" for t, o in steps[1:])
        print(f"- `{w}`: now {fmt(steps[0][1])}" + (f", then {desc}" if desc else ", no change planned"))

    if len(sys.argv) > 2:
        prev_version, prev = load(sys.argv[2])
        changed = [n for n in zones if n in prev and offsets(zones[n], now, 10, DAY) != offsets(prev[n], now, 10, DAY)]
        print(f"\n### Zones with future changes vs {prev_version}\n")
        print("\n".join(f"- `{n}`" for n in changed) if changed else "None.")
        if any(w in changed for w in WATCH):
            print("\n**⚠ A watched zone changed: install this update.**")


if __name__ == "__main__":
    main()
