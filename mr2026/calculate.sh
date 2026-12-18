#!/usr/bin/env bash
#
# Runs the whole pipeline. Everything printed on screen is also written to
# a log file, results/<COUNTRY>.log (for example results/IT.log), so that a
# run can be analysed later. The country is known only after the country
# menu of 0_download_csw_iso19139.py, so the output is first written to a
# temporary log and renamed at the end (also when the run is interrupted
# with Ctrl+C). If the country is not known, the log keeps the name
# results/calculate_<date>_<time>.log.
#
# Python interpreter: python3 by default, can be changed with
#   PYTHON=python ./calculate.sh

PYTHON="${PYTHON:-python3}"

RESULTS_DIR="results"
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG_FILE="$RESULTS_DIR/calculate_$STAMP.log"

mkdir -p "$RESULTS_DIR"

# Python writes to a pipe (tee), not to the terminal: without this the
# output would be buffered and shown on screen in blocks, not line by line.
export PYTHONUNBUFFERED=1

# Code of the country of the last harvest (same rule used for the names
# of results/<COUNTRY>.xlsx and results/<COUNTRY>.html), empty if unknown.
country_code() {
    "$PYTHON" - <<'EOF' 2>/dev/null
import json, re
try:
    with open("metadata/download_state.json", encoding="utf-8") as handle:
        state = json.load(handle)
    print(re.sub(r'[<>:"/\\|?*\s]', "_", str(state.get("country") or "").strip()))
except Exception:
    pass
EOF
}

# Rename the log after the country. Runs once, at the end of the script or
# when it is interrupted.
finish() {
    trap - EXIT
    local country
    country="$(country_code)"
    if [ -n "$country" ] && [ -f "$LOG_FILE" ]; then
        mv -f "$LOG_FILE" "$RESULTS_DIR/$country.log"
        LOG_FILE="$RESULTS_DIR/$country.log"
    fi
    echo "Log saved to: $LOG_FILE"
}

trap finish EXIT
trap 'exit 130' INT TERM

clear

{
    echo "=== calculate.sh started: $(date '+%Y-%m-%d %H:%M:%S') ==="
    echo

    "$PYTHON" 0_download_csw_iso19139.py
    "$PYTHON" 1_calculate_DSi1.1.py
    "$PYTHON" 2_calculate_DSi1.2.py
    "$PYTHON" 3_calculate_DSi1.3.py
    "$PYTHON" 4_calculate_DSi1.4.py
    "$PYTHON" 5_calculate_DSi1.5.py
    "$PYTHON" 6_calculate_DSi2.py
    "$PYTHON" 7_calculate_DSi2.1.py
    "$PYTHON" 8_calculate_DSi2.2.py
    "$PYTHON" 9_calculate_DSi2.3.py
    #"$PYTHON" 10_calculate_NSi2.py
    #"$PYTHON" 11_calculate_NSi2.1.py
    #"$PYTHON" 12_calculate_NSi2.2.py
    "$PYTHON" 13_calculate_NSi4.py
    "$PYTHON" 14_calculate_NSi4.1.py
    "$PYTHON" 15_calculate_NSi4.2.py
    "$PYTHON" 16_calculate_NSi4.3.py
    "$PYTHON" 17_calculate_NSi4.4.py
    #"$PYTHON" 20_calculate_NSi2.py
    #"$PYTHON" 21_calculate_NSi2.1.py
    #"$PYTHON" 22_calculate_NSi2.2.py
    "$PYTHON" 11_accessibility.py
    "$PYTHON" display_results.py
    "$PYTHON" save_summary.py
    "$PYTHON" generate_dashboard.py

    echo
    echo "=== calculate.sh finished: $(date '+%Y-%m-%d %H:%M:%S') ==="

# 2>&1: errors and warnings go to the log too. tee -i: tee ignores Ctrl+C,
# so the messages printed while the scripts stop are still logged.
} 2>&1 | tee -i "$LOG_FILE"
