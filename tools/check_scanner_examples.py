#!/usr/bin/env python3
"""Smoke-test actual pinned Kotlin and Android source sets in a full checkout."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/apps/skills/apps-mobile-development/scripts/inspect_mobile.py"


def inspect(path):
    return json.loads(subprocess.check_output([sys.executable, str(SCRIPT), str(ROOT / path)], text=True))


if __name__ == "__main__":
    auth = inspect("upstreams/supabase/supabase-kt/Auth")
    assert "src/commonTest" in auth["signals"]["tests"]["kotlin-multiplatform-tests"], auth["signals"]
    benchmarks = inspect("upstreams/android/nowinandroid/benchmarks")
    assert not any("src/main" in path for paths in benchmarks["signals"]["tests"].values() for path in paths)
    print("Pinned Kotlin Auth and Now in Android scanner smoke checks passed")
