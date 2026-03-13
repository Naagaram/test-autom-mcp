from __future__ import annotations

from pathlib import Path
import re


TIMESTAMP_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:,\d+|\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
)


def search_logs(log_path: str | Path, keyword: str, max_results: int = 200) -> dict:
    if not keyword or not keyword.strip():
        raise ValueError("keyword must be a non-empty string")

    path = Path(log_path)
    if not path.exists():
        raise FileNotFoundError(f"Log file not found: {path}")

    keyword_l = keyword.lower()
    matches = []

    with path.open("r", encoding="utf-8", errors="ignore") as fh:
        for line_num, line in enumerate(fh, start=1):
            if keyword_l in line.lower():
                timestamp_match = TIMESTAMP_RE.search(line)
                matches.append(
                    {
                        "line_number": line_num,
                        "timestamp": timestamp_match.group(1) if timestamp_match else None,
                        "line": line.rstrip("\n"),
                    }
                )
                if len(matches) >= max_results:
                    break

    return {
        "keyword": keyword,
        "match_count": len(matches),
        "matches": matches,
        "truncated": len(matches) >= max_results,
    }
