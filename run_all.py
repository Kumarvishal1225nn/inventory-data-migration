"""Run the whole project end-to-end (mock 1 to reproduce the defect, then mock 2)."""
import os
import subprocess
import sys

PY = sys.executable


def run(script, env=None):
    print(f"\n>>> {script}")
    subprocess.run([PY, script], check=True, env={**os.environ, **(env or {})})


run("src/01_generate_legacy_data.py")
run("src/02_run_migration.py", {"MOCK_RUN": "1"})       # mock migration 1 (date defect present)
run("src/03_run_sql_checks.py")
os.replace("outputs/validation_results.csv", "outputs/validation_results_mock1.csv")
run("src/02_run_migration.py")                          # mock migration 2 (TR-10 fixed)
run("src/03_run_sql_checks.py")
run("src/04_build_ba_artefacts.py")
run("src/05_powerbi_package.py")
print("\nDone. See outputs/, docs/, diagrams/.")
