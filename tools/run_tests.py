from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import sys
import time


SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


class ValidationError(ValueError):
    pass


def validate_name(name: str, field_name: str = "name") -> str:
    if not isinstance(name, str):
        raise ValidationError(f"{field_name} must be a string")
    value = name.strip()
    if not SAFE_NAME_RE.fullmatch(value):
        raise ValidationError(
            f"{field_name} must match {SAFE_NAME_RE.pattern} and be <= 128 chars"
        )
    return value


def safe_workspace_path(base_dir: Path, *parts: str) -> Path:
    candidate = (base_dir / Path(*parts)).resolve()
    base_resolved = base_dir.resolve()
    if base_resolved not in candidate.parents and candidate != base_resolved:
        raise ValidationError("Resolved path escapes workspace directory")
    return candidate


def _report_filename(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}_{stamp}.xml"


def run_pytest_command(
    base_dir: Path,
    args: list[str],
    report_prefix: str,
    timeout_seconds: int = 900,
) -> dict:
    reports_dir = safe_workspace_path(base_dir, "reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / _report_filename(report_prefix)

    command = [sys.executable, "-m", "pytest", "test-data", "--junitxml", str(report_path)] + args

    start = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            cwd=str(base_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        elapsed = time.perf_counter() - start
        return {
            "success": proc.returncode == 0,
            "return_code": proc.returncode,
            "command": command,
            "duration_seconds": round(elapsed, 3),
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "report_file": str(report_path),
        }
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - start
        return {
            "success": False,
            "return_code": None,
            "command": command,
            "duration_seconds": round(elapsed, 3),
            "stdout": exc.stdout or "",
            "stderr": (exc.stderr or "") + f"\nTimeout after {timeout_seconds}s",
            "report_file": str(report_path),
            "error": "timeout",
        }


def run_test(base_dir: Path, test_name: str) -> dict:
    safe_name = validate_name(test_name, "test_name")
    return run_pytest_command(base_dir, ["-k", safe_name], "single_test")


def run_test_suite(base_dir: Path, suite_name: str) -> dict:
    safe_suite = validate_name(suite_name, "suite_name")
    return run_pytest_command(base_dir, ["-m", safe_suite], "suite")
