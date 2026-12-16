#!/bin/bash
# Runs run.py in a private virtual screen of KWin: the screen, keys and LibreOffice of the real session are not touched.
#
#   tests/show/linux.sh [SCENARIO...]
#
# Settings: WIDTH and HEIGHT of a screen in pixels (2560x1440), SCREENS (1), SCALE (1), VCL - the interface of
# LibreOffice: kf6, gtk3, gtk4 or gen, FOLDER for the results, LIMIT in seconds (900).
# Needs kwin_wayland, spectacle and Python with PIL.
here=$(cd "$(dirname "$0")" && pwd)
folder=${FOLDER:-$(mktemp -d -t slides-show-test-XXXXXX)}
mkdir -p "$folder"
folder=$(cd "$folder" && pwd)
# A private runtime folder: a private bus with the real one would disturb the real session
runtime=$(mktemp -d -t slides-runtime-XXXXXX)
chmod 700 "$runtime"
export WIDTH=${WIDTH:-2560} HEIGHT=${HEIGHT:-1440} SCREENS=${SCREENS:-1} SCALE=${SCALE:-1}
export XDG_RUNTIME_DIR=$runtime XDG_CONFIG_HOME=$folder/config XDG_CACHE_HOME=$folder/cache
export KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 KWIN_WAYLAND_NO_PERMISSION_CHECKS=1
[ -n "$VCL" ] && export SAL_USE_VCLPLUGIN=$VCL

inner=$runtime/inner.sh
cat > "$inner" <<EOF
#!/bin/bash
# A panel at the bottom of every screen, the show must cover it. Needs GtkLayerShell, without it there is no panel
python3 "$here/panel.py" 2>/dev/null &
sleep 1.5
python3 -u "$here/run.py" --folder "$folder" $([ $# -gt 0 ] && printf '%q ' "$@") > "$folder/run.log" 2>&1
echo \$? > "$folder/exit-code"
EOF
chmod +x "$inner"
rm -f "$folder/exit-code" "$folder/run.log"
touch "$folder/run.log"
tail -n +1 -f "$folder/run.log" &
reader=$!

scale=()
[ "$SCALE" != 1 ] && scale=(--scale "$SCALE")
timeout "${LIMIT:-900}" dbus-run-session kwin_wayland --no-lockscreen --virtual --xwayland --width "$WIDTH" \
    --height "$HEIGHT" "${scale[@]}" --output-count "$SCREENS" --socket "wl-$$" --exit-with-session "$inner" \
    > "$folder/kwin.log" 2>&1
sleep 0.5
kill $reader 2>/dev/null

# Programs that the private session has left behind
for p in $(pgrep -u "$USER" .); do
    tr '\0' '\n' 2>/dev/null < "/proc/$p/environ" | grep -qx "XDG_RUNTIME_DIR=$runtime" && kill "$p" 2>/dev/null
done
rm -rf "$runtime"
echo "results: $folder"
exit "$(cat "$folder/exit-code" 2>/dev/null || echo 1)"
