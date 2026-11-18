#!/usr/bin/env bash
# Install the latest time zone update set on an Android 10 device over adb (root adbd required).
# Usage: update_tz.sh [-d host:port] [-r owner/repo] [-f]
#   -d  device host:port or serial (default $TZ_DEVICE)   -r  GitHub repo (default laruche/android10-tzdata)
#   -f  reinstall even if the device already has this version
# Rollback to the firmware's built-in data: adb shell rm -rf /data/misc/zoneinfo/current && adb reboot
set -euo pipefail
DEVICE=${TZ_DEVICE:-}
REPO=laruche/android10-tzdata
FORCE=0
while getopts "d:r:f" o; do
    case $o in d) DEVICE=$OPTARG ;; r) REPO=$OPTARG ;; f) FORCE=1 ;; *) exit 1 ;; esac
done
[ -n "$DEVICE" ] || { echo "Set -d <device> or TZ_DEVICE" >&2; exit 1; }
DST=/data/misc/zoneinfo/current
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
# adb shell reads stdin: keep it away from the prompts
a() { adb -s "$DEVICE" "$@" </dev/null; }

case $DEVICE in *:*) adb connect "$DEVICE" >/dev/null </dev/null ;; esac
[ "$(a shell id -u | tr -d '\r')" = 0 ] || { echo "adbd is not running as root on $DEVICE" >&2; exit 1; }
CURRENT=$(a shell "cat $DST/distro_version 2>/dev/null" | tr -d '\r' | cut -d'|' -f2)
echo "Device: ${CURRENT:-firmware data only}"

curl -sSfL "https://api.github.com/repos/$REPO/releases/latest" > "$TMP/release.json"
TAG=$(jq -r .tag_name "$TMP/release.json")
V=${TAG#tz-}
echo "Latest release: $V"
jq -r .body "$TMP/release.json" | awk '/^### Watched/{f=1;next} /^###/{f=0} f && /^- /'
if [ "$CURRENT" = "$V" ] && [ $FORCE = 0 ]; then echo "Already up to date."; exit 0; fi

for f in "tzset-$V.tar.gz" "tzset-$V.files.sha256" SHA256SUMS; do
    curl -sSfL -o "$TMP/$f" "https://github.com/$REPO/releases/download/$TAG/$f"
done
(cd "$TMP" && sha256sum -c --quiet SHA256SUMS)
tar xzf "$TMP/tzset-$V.tar.gz" -C "$TMP"
(cd "$TMP/tzset-$V" && sha256sum -c --quiet "../tzset-$V.files.sha256")
echo "Downloaded and verified tzset-$V."

read -rp "Install $V on $DEVICE? [y/N] " ok
[ "$ok" = y ] || exit 0
a push "$TMP/tzset-$V" /data/local/tmp/tzset >/dev/null
a push "$TMP/tzset-$V.files.sha256" /data/local/tmp/tzset.sha256 >/dev/null
# Stage next to the live directory, check it, then swap so the device never runs without data.
a shell "set -e; rm -rf $DST.new; cp -r /data/local/tmp/tzset $DST.new
cd $DST.new && sha256sum -c -s /data/local/tmp/tzset.sha256
chown -R system:system $DST.new && chmod 755 $DST.new $DST.new/icu
find $DST.new -type f -exec chmod 644 {} +
rm -rf $DST.old; [ -d $DST ] && mv $DST $DST.old; mv $DST.new $DST; rm -rf $DST.old
restorecon -R /data/misc/zoneinfo 2>/dev/null; rm -rf /data/local/tmp/tzset /data/local/tmp/tzset.sha256
cat $DST/distro_version"
echo
echo "Installed. Apps pick up the new rules after a reboot."
read -rp "Reboot $DEVICE now? Make sure no alarm is about to ring. [y/N] " ok
[ "$ok" = y ] || { echo "Reboot later with: adb -s $DEVICE reboot"; exit 0; }
# the connection drops while rebooting, so adb may report an error here
a reboot || true
sleep 20
for _ in $(seq 1 30); do
    adb disconnect "$DEVICE" >/dev/null 2>&1 </dev/null || true
    adb connect "$DEVICE" >/dev/null 2>&1 </dev/null || true
    [ "$(a shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && break
    sleep 5
done
a shell "dmesg | grep tzdatacheck | tail -1; echo; cat $DST/distro_version; echo; date"
