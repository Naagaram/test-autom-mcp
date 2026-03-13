from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import xml.etree.ElementTree as ET


@dataclass
class TestCaseResult:
    test_name: str
    status: str
    duration: float
    error_message: str | None


def _safe_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _status_from_case(case_elem: ET.Element) -> tuple[str, str | None]:
    failure = case_elem.find("failure")
    error = case_elem.find("error")
    skipped = case_elem.find("skipped")

    if failure is not None:
        message = _safe_text(failure.attrib.get("message")) or _safe_text(failure.text)
        return "failed", message
    if error is not None:
        message = _safe_text(error.attrib.get("message")) or _safe_text(error.text)
        return "error", message
    if skipped is not None:
        message = _safe_text(skipped.attrib.get("message")) or _safe_text(skipped.text)
        return "skipped", message
    return "passed", None


def _test_name(case_elem: ET.Element) -> str:
    classname = case_elem.attrib.get("classname", "").strip()
    name = case_elem.attrib.get("name", "unknown").strip()
    return f"{classname}.{name}" if classname else name


def parse_xml_report(report_path: str | Path) -> list[dict]:
    """
    Parse JUnit/TestNG-like XML report.

    Returns a list of dicts with:
    - test_name
    - status
    - duration
    - error_message
    """
    path = Path(report_path)
    if not path.exists():
        raise FileNotFoundError(f"Report not found: {path}")

    tree = ET.parse(path)
    root = tree.getroot()

    if root.tag == "testsuite":
        case_nodes = root.findall("testcase")
    elif root.tag == "testsuites":
        case_nodes = root.findall(".//testcase")
    else:
        # TestNG often includes <test-method ... status="FAIL"> rather than JUnit testcase
        case_nodes = root.findall(".//testcase")
        if not case_nodes:
            case_nodes = root.findall(".//test-method")

    results: list[dict] = []

    for node in case_nodes:
        if node.tag == "test-method":
            status_raw = node.attrib.get("status", "PASS").lower()
            status = {
                "pass": "passed",
                "passed": "passed",
                "fail": "failed",
                "failed": "failed",
                "skip": "skipped",
                "skipped": "skipped",
            }.get(status_raw, status_raw)
            name = node.attrib.get("name", "unknown")
            duration_ms = node.attrib.get("duration-ms", "0")
            try:
                duration = float(duration_ms) / 1000.0
            except ValueError:
                duration = 0.0

            error_elem = node.find("exception")
            error_message = None
            if error_elem is not None:
                error_message = _safe_text(error_elem.attrib.get("class")) or _safe_text(error_elem.text)

            result = TestCaseResult(name, status, duration, error_message)
            results.append(asdict(result))
            continue

        status, error_message = _status_from_case(node)
        try:
            duration = float(node.attrib.get("time", "0") or 0)
        except ValueError:
            duration = 0.0

        result = TestCaseResult(
            test_name=_test_name(node),
            status=status,
            duration=duration,
            error_message=error_message,
        )
        results.append(asdict(result))

    return results


def get_failed_tests_from_report(report_path: str | Path) -> list[dict]:
    parsed = parse_xml_report(report_path)
    return [item for item in parsed if item["status"] in {"failed", "error"}]
