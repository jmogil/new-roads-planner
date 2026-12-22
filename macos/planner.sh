#!/bin/bash
# Starts, checks and stops the planner's local server for the Mac app, New Roads Planner.app.
# build_app.py puts a copy in the app, and the app runs it:
#
#   planner.sh start FOLDER PORT APP_PID   starts webapp.py from FOLDER in the background, to stop
#                                          when process APP_PID (the app) exits. Prints its process id.
#   planner.sh ready PORT                  succeeds once the planner answers on PORT
#   planner.sh running PID                 succeeds while server PID is running
#   planner.sh stop PID                    stops server PID, waiting up to 10 seconds for it
#   planner.sh log                         the end of the server's log, for error messages
#
# The server's log is ~/Library/Logs/New Roads Planner.log, which Console can show. The one
# before it is kept as "New Roads Planner (previous).log".

set -u
log="$HOME/Library/Logs/New Roads Planner.log"

is_server() {  # is process $1 the planner's server? Checked so a reused process id is left alone
    ps -p "$1" -o command= 2>/dev/null | grep -q 'webapp\.py'
}

case "${1-}" in
start)
    folder=$2 port=$3 app=$4
    if ! cd "$folder" 2>/dev/null; then
        echo "Couldn't open the planner's folder, $folder. If you've moved it, build the app again." >&2
        exit 1
    fi
    if [ ! -x .venv/bin/python ] || [ ! -f webapp.py ]; then
        echo "The planner isn't installed in $folder. Follow the install steps in its README." >&2
        exit 1
    fi
    mkdir -p "$(dirname "$log")"
    [ -f "$log" ] && mv -f "$log" "${log%.log} (previous).log"
    PYTHONUTF8=1 .venv/bin/python -u webapp.py --no-browser --port "$port" --watch-pid "$app" \
        </dev/null >"$log" 2>&1 &
    echo $!
    ;;
ready)
    curl -s -m 2 "http://127.0.0.1:$2/api/config" 2>/dev/null | grep -q '"version"'
    ;;
running)
    is_server "$2"
    ;;
stop)
    is_server "$2" || exit 0
    kill "$2" 2>/dev/null
    for _ in $(seq 40); do
        is_server "$2" || exit 0
        sleep 0.25
    done
    kill -9 "$2" 2>/dev/null
    exit 0
    ;;
log)
    tail -n 12 "$log" 2>/dev/null
    if grep -q "Address already in use" "$log" 2>/dev/null; then
        echo
        echo "Another program is using the planner's port. Quit it, or build the app for another port:" \
             ".venv/bin/python macos/build_app.py --port 8767"
    fi
    if grep -q "Operation not permitted" "$log" 2>/dev/null; then
        echo
        echo "macOS stopped it opening a file. Allow New Roads Planner in System Settings >" \
             "Privacy & Security > Files & Folders, then open it again."
    fi
    echo
    echo "The full log is in ~/Library/Logs/New Roads Planner.log."
    ;;
*)
    echo "usage: planner.sh start FOLDER PORT APP_PID | ready PORT | running PID | stop PID | log" >&2
    exit 2
    ;;
esac
