#!/system/bin/sh
# Supervised session only. After verifying the unique authorized USB R1,
# transport, approved APK, owner, LOCKED and foreground reader, run
# adb -t <verified-transport> shell -tt "sh -c $(python3 -c 'import shlex,sys; print(shlex.quote(sys.stdin.read()))' < tooling/device/primer-side.sh)"
# Keep the terminal attached. Ctrl-C ends the foreground pipeline.
# AOSP toolbox/getevent.c uses CLOCK_MONOTONIC (Android uptime) and
# setbuf(stdout, NULL). Reject its clock warning and any malformed stream.
set -eu
[ "$#" = 0 ] || exit 1
[ "$(id -u)" = 2000 ] || exit 1
[ "$(getprop ro.product.device)" = r1 ] || exit 1
[ "$(getprop ro.haretic.version)" = haretic-20261222-1654-nightly ] || exit 1
[ "$(getprop ro.build.version.sdk)" = 37 ] || exit 1
[ "$(getprop ro.kernel.qemu)" = "" ] || exit 1

check_owner() {
    [ "$(am get-current-user)" = 0 ] &&
        [ "$(dpm list-owners)" = 'User 0: admin=org.primer.book/org.primer.policy.PrimerAdmin,DeviceOwner' ]
}
check_owner || exit 1

node=
for path in /sys/class/input/event*/device/name; do
    IFS= read -r name < "$path" || exit 1
    [ "$name" = mtk-pmic-keys ] || continue
    [ -z "$node" ] || exit 1
    event=${path%/device/name}
    node=/dev/input/${event##*/}
done
[ -c "$node" ] || exit 1

# Bound the session even if the USB connection disappears.
timeout 300 getevent -qt "$node" 2>&1 | {
    down=
    while read -r stamp type code value extra; do
        # getevent pads seconds inside the opening bracket.
        if [ "$stamp" = "[" ]; then
            stamp="[$type"
            type=$code
            code=$value
            value=$extra
            extra=
        fi
        [ -z "$extra" ] || exit 1
        case "$stamp" in
            '['*.[0-9][0-9][0-9][0-9][0-9][0-9]']') ;;
            *) exit 1 ;;
        esac
        seconds=${stamp#\[}
        seconds=${seconds%%.*}
        case "$seconds" in
            ''|*[!0-9]*|0?*|???????????*) exit 1 ;;
        esac
        case "$type:$code:$value" in
            0000:0003:*) exit 1 ;; # SYN_DROPPED
            0001:0074:*) ;;
            *) continue ;;
        esac
        fraction=${stamp#*.}
        ms=$((seconds * 1000 + 1${fraction%????} - 1000))
        case "$value" in
            00000001)
                [ -z "$down" ] || exit 1
                down=$ms ;;
            00000000)
                [ -n "$down" ] || continue
                duration=$((ms - down))
                if [ "$duration" -gt 0 ] && [ "$duration" -le 350 ]; then
                    check_owner || exit 1
                    am broadcast --user 0 --receiver-registered-only -p org.primer.book \
                        -a org.primer.book.SIDE_CLICK --el down "$down" --el up "$ms" >/dev/null
                fi
                down= ;;
            00000002) down= ;;
            *) exit 1 ;;
        esac
    done
    exit 1
}
