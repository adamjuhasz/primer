#!/system/bin/sh
# Supervised session only. After verifying the unique authorized USB R1,
# transport, approved APK, owner, LOCKED and foreground reader, run
# adb -t <verified-transport> shell -tt "sh -c $(python3 -c 'import shlex,sys; print(shlex.quote(sys.stdin.read()))' < tooling/device/primer-side.sh)"
# Keep the terminal attached. Ctrl-C ends the foreground pipeline. For a
# non-billing timing check append " primer-side --observe" to the sh -c command.
set -eu
observe=0
if [ "$#" != 0 ]; then
    [ "$#" = 1 ] && [ "$1" = --observe ] || exit 1
    observe=1
fi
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

# This nightly exposes two POWER devices. Use only Android's own power-policy
# event, filtered at source by server PID and tag. Timestamps use Android uptime.
server=$(pidof system_server)
case "$server" in ''|*[!0-9]*) exit 1 ;; esac
timeout 300 logcat -b events --pid="$server" -v threadtime,monotonic,usec \
    -T 1 -s intercept_power:I 2>/dev/null | {
    down=
    while read -r stamp pid tid level tag action extra; do
        case "$stamp" in
            ---------*) continue ;;
            *.[0-9][0-9][0-9][0-9][0-9][0-9]) ;;
            *) exit 1 ;;
        esac
        [ "$pid" = "$server" ] && [ "$level" = I ] &&
            [ "$tag" = intercept_power: ] && [ -z "$extra" ] || exit 1
        seconds=${stamp%.*}
        case "$seconds" in
            ''|*[!0-9]*|0?*|???????????*) exit 1 ;;
        esac
        fraction=${stamp#*.}
        ms=$((seconds * 1000 + 1${fraction%???} - 1000))
        case "$action" in
            '[ACTION_DOWN,0,1]')
                down=$ms
                thread=$tid ;;
            '[ACTION_UP,0,0]')
                [ -n "$down" ] || continue
                [ "$thread" = "$tid" ] || exit 1
                duration=$((ms - down))
                if [ "$duration" -gt 0 ] && [ "$duration" -le 350 ]; then
                    check_owner || exit 1
                    if [ "$observe" = 1 ]; then
                        echo "press $down $ms"
                    else
                        am broadcast --user 0 --receiver-registered-only -p org.primer.book \
                            -a org.primer.book.SIDE_CLICK --el down "$down" --el up "$ms" >/dev/null
                    fi
                fi
                down= ;;
            *) down= ;;
        esac
    done
    exit 1
}
