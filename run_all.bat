@echo off
rem Usage: run_all.bat "C:\path\to\SCHEMA_EVO_2019_PUBLIC"
if "%~1"=="" (echo Give the path to the SCHEMA_EVO_2019_PUBLIC folder & exit /b 1)
set SCHEMA=%~1
set SYN=%~dp0synthea_csv
cd /d "%~dp0code"
python validate_parser.py "%SCHEMA%" > parser_validation.txt || exit /b 1
python run_main.py "%SCHEMA%" "%SYN%" out_main 5 || exit /b 1
python analyse_main.py out_main > out_main\analysis_output.txt || exit /b 1
python sensitivity.py "%SCHEMA%" "%SYN%" > out_main\sensitivity_output.txt || exit /b 1
python evidence.py out_main\evidence.csv || exit /b 1
python robust.py "%SCHEMA%" "%SYN%" out_robust || exit /b 1
python robust_q0.py "%SCHEMA%" "%SYN%" out_robust || exit /b 1
python analyse_robust.py > out_robust\robust_output.txt || exit /b 1
python calibrated.py "%SCHEMA%" "%SYN%" out_calibrated || exit /b 1
python analyse_calibrated.py out_calibrated > out_calibrated\calibrated_output.txt || exit /b 1
echo All runs finished. Results are in code\out_main, code\out_robust and code\out_calibrated.
