"""Read-only probe of the official JRA smartphone host for one audited class gap."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from import_jra_html_results import validate_complete_races  # noqa: E402
from jra_html_parser import fetch_result_html, parse_result_html  # noqa: E402

# One known flat race whose www.jra.go.jp source is in a 403 cooldown.
# The CNAME is copied exactly from the official JRA HTML catalog.
SOURCE_URL = (
    "https://sp.jra.jp/JRADB/accessS.html?"
    "CNAME=pw01sde1009202605020620261206%2F60"
)
EXPECTED = {
    "date": "2026-12-06",
    "track": "阪神",
    "race_number": 6,
    "runner_rows": 12,
}


def main() -> None:
    # Log only the redirect destination's scheme, host, and path. This is a
    # read-only diagnostic; it does not relax the production URL allowlist.
    request = Request(SOURCE_URL, headers={"User-Agent": "JRA-Horse-Data-Lab/1.0"})
    with urlopen(request, timeout=30) as response:
        redirected = urlparse(response.geturl())
        print(json.dumps({
            "redirect_diagnostic": {
                "scheme": redirected.scheme,
                "host": redirected.hostname,
                "path": redirected.path,
                "content_type": response.headers.get("Content-Type", ""),
            }
        }, ensure_ascii=False))
    html = fetch_result_html(SOURCE_URL)
    rows = parse_result_html(html, source_url=SOURCE_URL)
    accepted, rejected = validate_complete_races(rows)
    race = ({
        "date": rows[0].get("date"),
        "track": rows[0].get("track"),
        "race_number": rows[0].get("race_number"),
        "race_class": rows[0].get("race_class"),
        "runner_rows": len(rows),
        "horse_numbers": sorted(row.get("horse_number") for row in rows),
    } if rows else None)
    result = {
        "probe": "jra_official_sp_host_class_recovery",
        "read_only": True,
        "source_url": SOURCE_URL,
        "expected": EXPECTED,
        "observed": race,
        "accepted_rows": len(accepted),
        "rejected_races": rejected,
        "class_available": bool(rows) and len({row.get("race_class") for row in rows}) == 1
            and bool(rows[0].get("race_class")),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if (
        not rows
        or len(accepted) != EXPECTED["runner_rows"]
        or rejected
        or any(race.get(key) != value for key, value in EXPECTED.items() if key != "runner_rows")
        or len(rows) != EXPECTED["runner_rows"]
        or not result["class_available"]
    ):
        raise SystemExit("Official smartphone-host result did not pass exact race and complete-table validation")


if __name__ == "__main__":
    main()
