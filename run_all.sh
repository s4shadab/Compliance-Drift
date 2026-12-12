#!/bin/sh
# Usage: ./run_all.sh /path/to/SCHEMA_EVO_2019_PUBLIC
set -e
[ -n "$1" ] || { echo "Give the path to the SCHEMA_EVO_2019_PUBLIC folder"; exit 1; }
SCHEMA=$(cd "$1" && pwd); HERE=$(cd "$(dirname "$0")" && pwd); SYN="$HERE/synthea_csv"
cd "$HERE/code"
python3 validate_parser.py "$SCHEMA" > parser_validation.txt
python3 run_main.py "$SCHEMA" "$SYN" out_main 5
python3 analyse_main.py out_main > out_main/analysis_output.txt
python3 sensitivity.py "$SCHEMA" "$SYN" > out_main/sensitivity_output.txt
python3 evidence.py out_main/evidence.csv
python3 robust.py "$SCHEMA" "$SYN" out_robust
python3 robust_q0.py "$SCHEMA" "$SYN" out_robust
python3 analyse_robust.py > out_robust/robust_output.txt
python3 calibrated.py "$SCHEMA" "$SYN" out_calibrated
python3 analyse_calibrated.py out_calibrated > out_calibrated/calibrated_output.txt
echo "All runs finished. Results are in code/out_main, code/out_robust and code/out_calibrated."
