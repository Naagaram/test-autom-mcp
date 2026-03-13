from __future__ import annotations

from pathlib import Path
import json
import re

from fastmcp import FastMCP

from tools.json_compare import compare_json_values
from tools.log_analyzer import search_logs as search_log_file
from tools.report_parser import get_failed_tests_from_report, parse_xml_report
from tools.run_tests import ValidationError, run_test as execute_test
from tools.run_tests import run_test_suite as execute_suite
from tools.run_tests import validate_name


BASE_DIR = Path(__file__).resolve().parent
REPORTS_DIR = BASE_DIR / "reports"
LOG_FILE = BASE_DIR / "logs" / "app.log"

mcp = FastMCP("test-automation-mcp")


def _ok(data: dict) -> dict:
    return {"ok": True, "data": data}


def _error(message: str, code: str = "tool_error") -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def _latest_report_path() -> Path | None:
    xml_files = sorted(REPORTS_DIR.glob("*.xml"), key=lambda p: p.stat().st_mtime, reverse=True)
    return xml_files[0] if xml_files else None


def _parse_schema_input(api_schema: str) -> dict:
    try:
        payload = json.loads(api_schema)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"api_schema must be valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValidationError("api_schema JSON root must be an object")
    return payload


def _build_test_case_suggestions(schema: dict) -> list[dict]:
    test_cases: list[dict] = []
    paths = schema.get("paths", {})
    if isinstance(paths, dict):
        for route, methods in paths.items():
            if not isinstance(methods, dict):
                continue
            for method, details in methods.items():
                if method.lower() not in {"get", "post", "put", "patch", "delete", "options", "head"}:
                    continue
                details = details if isinstance(details, dict) else {}
                operation_id = details.get("operationId") or f"{method.upper()} {route}"
                responses = details.get("responses", {}) if isinstance(details.get("responses"), dict) else {}
                response_codes = sorted([str(code) for code in responses.keys()])

                test_cases.append(
                    {
                        "name": f"{operation_id} - success path",
                        "method": method.upper(),
                        "path": route,
                        "goal": "Verify success response contract and status code",
                        "checks": [
                            "Status code is expected success code",
                            "Response body matches schema",
                            "Required headers are present",
                        ],
                        "expected_status_candidates": [c for c in response_codes if c.startswith("2")],
                    }
                )

                test_cases.append(
                    {
                        "name": f"{operation_id} - invalid input",
                        "method": method.upper(),
                        "path": route,
                        "goal": "Verify validation for invalid or missing required fields",
                        "checks": [
                            "Error status returned (4xx)",
                            "Error body includes actionable message",
                            "No server-side crash",
                        ],
                        "expected_status_candidates": [c for c in response_codes if c.startswith("4")],
                    }
                )

                test_cases.append(
                    {
                        "name": f"{operation_id} - unauthorized access",
                        "method": method.upper(),
                        "path": route,
                        "goal": "Verify protected endpoints enforce authentication/authorization",
                        "checks": [
                            "Request without auth token is rejected",
                            "Forbidden scope is rejected",
                            "Error payload does not leak internals",
                        ],
                        "expected_status_candidates": [c for c in response_codes if c in {"401", "403"}],
                    }
                )

    return test_cases


@mcp.tool()
def run_test(test_name: str) -> dict:
    """Run a single test by name safely via pytest -k."""
    try:
        result = execute_test(BASE_DIR, test_name)
        return _ok(result)
    except ValidationError as exc:
        return _error(str(exc), "validation_error")
    except Exception as exc:
        return _error(str(exc))


@mcp.tool()
def run_test_suite(suite_name: str) -> dict:
    """Run a test suite by marker name safely via pytest -m."""
    try:
        result = execute_suite(BASE_DIR, suite_name)
        return _ok(result)
    except ValidationError as exc:
        return _error(str(exc), "validation_error")
    except Exception as exc:
        return _error(str(exc))


@mcp.tool()
def get_failed_tests() -> dict:
    """Get failed/error tests from the latest XML report in reports/."""
    try:
        report = _latest_report_path()
        if report is None:
            return _ok({"report_file": None, "failed_tests": []})
        failed = get_failed_tests_from_report(report)
        return _ok({"report_file": str(report), "failed_tests": failed, "count": len(failed)})
    except Exception as exc:
        return _error(str(exc))


@mcp.tool()
def compare_json(expected_json: str, actual_json: str) -> dict:
    """Compare two JSON payloads and return structured differences."""
    try:
        diff = compare_json_values(expected_json, actual_json)
        return _ok(diff)
    except ValueError as exc:
        return _error(str(exc), "validation_error")
    except Exception as exc:
        return _error(str(exc))


@mcp.tool()
def search_logs(keyword: str) -> dict:
    """Search logs/app.log and return matching lines and timestamps."""
    try:
        if not isinstance(keyword, str) or not keyword.strip():
            raise ValidationError("keyword must be a non-empty string")
        if len(keyword.strip()) > 256:
            raise ValidationError("keyword must be <= 256 characters")
        result = search_log_file(LOG_FILE, keyword)
        return _ok(result)
    except (ValidationError, FileNotFoundError) as exc:
        return _error(str(exc), "validation_error")
    except Exception as exc:
        return _error(str(exc))


@mcp.tool()
def analyze_test_failure(test_name: str) -> dict:
    """Analyze a test failure using the latest report and matching log snippets."""
    try:
        safe_test_name = validate_name(test_name, "test_name")

        report = _latest_report_path()
        if report is None:
            return _ok(
                {
                    "test_name": safe_test_name,
                    "report_file": None,
                    "status": "unknown",
                    "analysis": "No report files found in reports/.",
                    "log_matches": [],
                }
            )

        parsed_tests = parse_xml_report(report)

        matched = [
            t
            for t in parsed_tests
            if t["test_name"] == safe_test_name or t["test_name"].endswith(f".{safe_test_name}")
        ]
        if not matched:
            fallback = [t for t in parsed_tests if safe_test_name.lower() in t["test_name"].lower()]
            matched = fallback[:1]

        test_result = matched[0] if matched else None
        logs = search_log_file(LOG_FILE, safe_test_name, max_results=50) if LOG_FILE.exists() else {"matches": []}

        if not test_result:
            return _ok(
                {
                    "test_name": safe_test_name,
                    "report_file": str(report),
                    "status": "not_found",
                    "analysis": "Test not found in latest report.",
                    "log_matches": logs.get("matches", []),
                }
            )

        if test_result["status"] in {"failed", "error"}:
            analysis = "Failure detected in report. Check error_message and matching logs for root cause hints."
        elif test_result["status"] == "skipped":
            analysis = "Test was skipped. Review suite markers, dependencies, or skip conditions."
        else:
            analysis = "Test passed in latest run; no failure analysis needed for this report."

        return _ok(
            {
                "test_name": test_result["test_name"],
                "report_file": str(report),
                "status": test_result["status"],
                "duration": test_result["duration"],
                "error_message": test_result["error_message"],
                "analysis": analysis,
                "log_matches": logs.get("matches", []),
            }
        )

    except ValidationError as exc:
        return _error(str(exc), "validation_error")
    except Exception as exc:
        return _error(str(exc))


@mcp.tool()
def suggest_test_cases(api_schema: str) -> dict:
    """Suggest test cases from an OpenAPI-like schema JSON string."""
    try:
        schema = _parse_schema_input(api_schema)
        suggestions = _build_test_case_suggestions(schema)

        if not suggestions:
            return _ok(
                {
                    "count": 0,
                    "test_cases": [],
                    "note": "No OpenAPI paths detected. Expected JSON with a top-level 'paths' object.",
                }
            )

        return _ok({"count": len(suggestions), "test_cases": suggestions})
    except ValidationError as exc:
        return _error(str(exc), "validation_error")
    except Exception as exc:
        return _error(str(exc))


if __name__ == "__main__":
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "logs").mkdir(parents=True, exist_ok=True)
    if not LOG_FILE.exists():
        LOG_FILE.write_text("", encoding="utf-8")
    mcp.run()
