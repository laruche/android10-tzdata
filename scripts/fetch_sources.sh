#!/usr/bin/env bash
# Download and verify the sources for one IANA release into $WORK:
#   IANA tzdata + tzcode (GPG-verified against base/iana-tz-eggert.asc), zic built from tzcode,
#   ICU time zone .res files from unicode-org/icu-data.
# Usage: fetch_sources.sh [version]   (default: latest)
# Exit code 2 = ICU files not published yet for this version (retry later).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-$ROOT/work}
V=${1:-latest}
rm -rf "$WORK" && mkdir -p "$WORK/iana" "$WORK/tzcode" "$WORK/icu" "$WORK/gnupg"
chmod 700 "$WORK/gnupg"
export GNUPGHOME=$WORK/gnupg
gpg --quiet --import "$ROOT/base/iana-tz-eggert.asc"

url() { [ "$V" = latest ] && echo "https://data.iana.org/time-zones/$1-latest.tar.gz" \
                          || echo "https://data.iana.org/time-zones/releases/$1$V.tar.gz"; }
for f in tzdata tzcode; do
    curl -sSfL -o "$WORK/$f.tar.gz" "$(url $f)"
    curl -sSfL -o "$WORK/$f.tar.gz.asc" "$(url $f).asc"
    gpg --verify "$WORK/$f.tar.gz.asc" "$WORK/$f.tar.gz" 2>&1 \
        | grep -q "7E3792A9D8ACF7D633BC1588ED97E90E62AA7E34" \
        || { echo "Signature check failed for $f" >&2; exit 1; }
done
tar xzf "$WORK/tzdata.tar.gz" -C "$WORK/iana"
tar xzf "$WORK/tzcode.tar.gz" -C "$WORK/tzcode"
VERSION=$(cat "$WORK/iana/version")
cp "$WORK"/iana/* "$WORK/tzcode/"
make -s -C "$WORK/tzcode" zic >/dev/null

for r in metaZones timezoneTypes windowsZones zoneinfo64; do
    if ! curl -sSfL -o "$WORK/icu/$r.res" \
        "https://raw.githubusercontent.com/unicode-org/icu-data/main/tzdata/icunew/$VERSION/44/le/$r.res"; then
        echo "ICU data for $VERSION not published yet" >&2
        exit 2
    fi
done
echo "$VERSION"
