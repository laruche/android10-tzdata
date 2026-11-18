#!/usr/bin/env python3
"""Build an Android 10 time zone update set for /data/misc/zoneinfo/current.

Usage: build_tzset.py <extracted IANA tzdata dir> <ICU .res dir (44/le)> <output dir>

Reproduces the layout of the Android 10 com.android.tzdata APEX
(tz data set format 003.001):
- tzdata: header "tzdataVVVVV\\0" + 3 big-endian offsets (index, data, zone.tab),
  sorted index (40-byte name, start, length, 0), deduplicated "fat" TZif data,
  then zone.tab without comments;
- icu/icu_tzdata.dat: ICU package (item prefix icudt63l/) of the 4 time zone .res files;
- tzlookup.xml: AOSP 2019b file with ianaversion updated;
- tz_version and distro_version: 003.001|<version>|001
  (tzdatacheck deletes the directory at boot if distro_version is missing).

Set ZIC to the zic binary built from the matching tzcode release.
"""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_TZLOOKUP = os.path.join(ROOT, "base", "tzlookup-2019b.xml")
SOURCES = ["africa", "antarctica", "asia", "australasia", "etcetera",
           "europe", "northamerica", "southamerica", "backward"]
ICU_RES = ["metaZones.res", "timezoneTypes.res", "windowsZones.res", "zoneinfo64.res"]
ICU_PREFIX = "icudt63l"  # Android 10 ships ICU 63
FORMAT = "003.001"


def build_tzdata(iana_dir, out_path):
    version = open(os.path.join(iana_dir, "version")).read().strip()
    with tempfile.TemporaryDirectory() as zdir:
        srcs = [os.path.join(iana_dir, s) for s in SOURCES if os.path.exists(os.path.join(iana_dir, s))]
        subprocess.run([os.environ.get("ZIC", "zic"), "-b", "fat", "-d", zdir] + srcs, check=True)
        names = []
        for root, _, files in os.walk(zdir):
            for f in files:
                names.append(os.path.relpath(os.path.join(root, f), zdir))
        names.sort(key=lambda n: n.encode())
        index, data, seen = [], bytearray(), {}
        for n in names:
            blob = open(os.path.join(zdir, n), "rb").read()
            if not blob.startswith(b"TZif"):
                continue
            if blob not in seen:
                seen[blob] = len(data)
                data += blob
            index.append((n, seen[blob], len(blob)))
    zonetab = "".join(l + "\n" for l in open(os.path.join(iana_dir, "zone.tab"))
                      .read().splitlines() if l and not l.startswith("#"))
    header_len = 12 + 12
    index_len = 52 * len(index)
    out = bytearray(("tzdata" + version).encode().ljust(12, b"\0"))
    out += struct.pack(">iii", header_len, header_len + index_len,
                       header_len + index_len + len(data))
    for n, start, length in index:
        out += n.encode().ljust(40, b"\0") + struct.pack(">iii", start, length, 0)
    out += data + zonetab.encode()
    open(out_path, "wb").write(out)
    return version, len(index)


def build_icu(res_dir, out_path):
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, ICU_PREFIX))
        for r in ICU_RES:
            shutil.copy(os.path.join(res_dir, r), os.path.join(tmp, ICU_PREFIX, r))
        lst = os.path.join(tmp, "list.txt")
        open(lst, "w").write("".join(f"{ICU_PREFIX}/{r}\n" for r in ICU_RES))
        # icupkg names items after the output file, so build icudt63l.dat then rename it
        pkg = os.path.join(tmp, ICU_PREFIX + ".dat")
        subprocess.run(["icupkg", "-tl", "-s", tmp, "-a", lst, "new", pkg], check=True)
        shutil.move(pkg, out_path)


def main():
    iana_dir, res_dir, out = sys.argv[1:4]
    os.makedirs(os.path.join(out, "icu"), exist_ok=True)
    version, count = build_tzdata(iana_dir, os.path.join(out, "tzdata"))
    build_icu(res_dir, os.path.join(out, "icu", "icu_tzdata.dat"))
    xml = open(BASE_TZLOOKUP).read()
    xml = re.sub(r'ianaversion="[^"]*"', f'ianaversion="{version}"', xml, count=1)
    open(os.path.join(out, "tzlookup.xml"), "w").write(xml)
    for vf in ("tz_version", "distro_version"):
        open(os.path.join(out, vf), "w").write(f"{FORMAT}|{version}|001")
    print(f"{out}: tzdata {version}, {count} zones")


if __name__ == "__main__":
    main()
