#!/usr/bin/env bash
# Normal stock game launch only. Requires existing authorized direct-feed package,
# licensed game content, Xvfb, xauth, PulseAudio, xdotool and ImageMagick.
set -euo pipefail
[[ "$#" -ge 7 ]] || { echo 'run-linux.sh RUN SECONDS GAME PROFILE_ROOT MODE CHECKER_DLL -- [normal game launch arguments]' >&2; exit 2; }
run="$(realpath -m "$1")"; seconds="$2"; game="$(realpath "$3")"; root="$(realpath -m "$4")"; mode="$5"; checker="$6"; [[ "$mode" == baseline ]] || checker="$(realpath "$checker")"; shift 6
[[ "$1" == -- ]] || exit 2; shift
[[ "$seconds" =~ ^[0-9]+$ && "$seconds" -ge 120 && "$seconds" -le 900 && "$mode" =~ ^(baseline|observe|panel|heldout)$ ]] || exit 2
[[ -d "$run" && ! -e "$run/game-exit" && ! -e "$run/events.jsonl" && ! -e "$run/livecheck-ready" ]] || exit 2
folder="$(dirname "$game")"; [[ -f "$folder/run_bepinex.sh" ]] || exit 2
if [[ "$mode" != baseline ]];then [[ -f "$folder/hapticbridge.runtime-mono.package.json" ]] || exit 2;fi
managed="$folder/$(basename "$game" .x86_64)_Data/Managed/Assembly-CSharp.dll"; [[ -f "$managed" ]] || exit 2
sha256sum "$game" "$managed" > "$run/original-before.sha256"; if [[ "$mode" != baseline ]];then cp "$folder/hapticbridge.runtime-mono.package.json" "$run/package-receipt.json";fi
mkdir -p "$run"/{home,config,data,runtime,pulse}; chmod 700 "$run" "$run/runtime" "$run/pulse"
export HOME="$run/home" XDG_CONFIG_HOME="$run/config" XDG_DATA_HOME="$run/data" XDG_RUNTIME_DIR="$run/runtime"
export LIBGL_ALWAYS_SOFTWARE=1
# Separate X display and private local sound sink, no user listening changes.
display="${HB_TEST_DISPLAY:-178}"; pulseport="${HB_TEST_PULSEPORT:-4729}"
[[ "$display" =~ ^[0-9]+$ && "$pulseport" =~ ^[0-9]+$ ]] || exit 2
export DISPLAY=127.0.0.1:$display XAUTHORITY="$run/xauth" PULSE_SERVER=tcp:127.0.0.1:$pulseport PULSE_RUNTIME_PATH="$run/pulse"
touch "$XAUTHORITY";chmod 600 "$XAUTHORITY";xauth -f "$XAUTHORITY" add "$DISPLAY" MIT-MAGIC-COOKIE-1 "$(openssl rand -hex 16)"
unset HB_GENERIC_EVENT_FEED HB_RUNTIME_FEED_SESSION
if [[ "$mode" != baseline ]];then export HB_GENERIC_EVENT_FEED="$run/events.jsonl";fi
if [[ "$mode" == heldout ]];then export HB_RUNTIME_FEED_SESSION="$(openssl rand -hex 16)";printf '%s\n' "$HB_RUNTIME_FEED_SESSION" > "$run/session-nonce";chmod 600 "$run/session-nonce";fi
xpid=;ppid=;gpid=;cpid=;cleanup(){ for p in "$gpid" "$cpid" "$ppid" "$xpid";do [[ -z "$p" ]] || kill "$p" 2>/dev/null || true;done; };trap cleanup EXIT
xvfb=(Xvfb); if [[ -n "${HB_X11_ROOT:-}" ]]; then xvfb=(env "LD_LIBRARY_PATH=$HB_X11_ROOT/usr/lib/x86_64-linux-gnu" "$HB_X11_ROOT/usr/bin/Xvfb");fi
"${xvfb[@]}" ":$display" -screen 0 960x540x24 -nolisten unix -listen tcp -auth "$XAUTHORITY" -noreset >"$run/xvfb.log" 2>&1 & xpid=$!
for i in $(seq 1 60);do xdpyinfo >/dev/null 2>&1 && break;sleep .1;done;xdpyinfo >/dev/null
pulseaudio --daemonize=no --exit-idle-time=-1 --use-pid-file=no --disable-shm=true -n -L 'module-null-sink sink_name=hblab rate=48000 channels=2' -L "module-native-protocol-tcp listen=127.0.0.1 port=$pulseport auth-ip-acl=127.0.0.1" >"$run/pulse.log" 2>&1 & ppid=$!
for i in $(seq 1 60);do pactl info >/dev/null 2>&1 && break;sleep .1;done;pactl list short sinks >"$run/sinks.txt"
dotnet="${HB_DOTNET:-dotnet}";config=();if [[ -n "${HB_CHECKER_RUNTIME_CONFIG:-}" ]];then config=(exec --runtimeconfig "$HB_CHECKER_RUNTIME_CONFIG");fi
if [[ "$mode" != baseline ]];then
"$dotnet" "${config[@]}" "$checker" "$run" "$((seconds+25))" "$game" "$root" "$mode" >"$run/livecheck.log" 2>&1 & cpid=$!
for i in $(seq 1 100);do [[ -e "$run/livecheck-ready" ]] && break; kill -0 "$cpid"; sleep .1;done;test -e "$run/livecheck-ready"
fi
(cd "$folder";timeout --signal=TERM --kill-after=5 "$seconds" bash ./run_bepinex.sh "./$(basename "$game")" -screen-width 960 -screen-height 540 -screen-fullscreen 0 -force-glcore -logFile "$run/game.log" "$@") >"$run/stdout.log" 2>&1 & gpid=$!
# Operator sends ordinary UI actions through a private local queue using the
# per-window focus and bounded xdotool actions in ui-actions.py.
while kill -0 "$gpid" 2>/dev/null;do
 if [[ -f "$run/ui-command.json" ]];then mv "$run/ui-command.json" "$run/ui-command.active";set +e;python3 "$(dirname "$0")/ui-actions.py" "$run" >>"$run/ui-actions.log" 2>&1;rc=$?;set -e;echo "$rc" >"$run/ui-command.done";fi
 sleep .08
done
set +e;wait "$gpid";gstatus=$?;gpid=;set -e;echo "$gstatus" >"$run/game-exit"
cstatus=0;if [[ -n "$cpid" ]];then set +e;wait "$cpid";cstatus=$?;cpid=;set -e;echo "$cstatus" >"$run/checker-exit";else echo baseline-no-checker >"$run/checker-exit";fi
sha256sum -c "$run/original-before.sha256" >"$run/original-after-check.txt"
echo "Stock game exit=$gstatus, checker exit=$cstatus";[[ "$gstatus" == 0 && "$cstatus" == 0 ]]
