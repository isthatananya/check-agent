"""python -m checkagent check ...  (see checkagent/check.py)"""
import sys

from .check import main as check_main

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] != "check":
        print("usage: python -m checkagent check --actions \"search view edit run_tests!\" [--json]")
        raise SystemExit(2)
    raise SystemExit(check_main(sys.argv[2:]))
