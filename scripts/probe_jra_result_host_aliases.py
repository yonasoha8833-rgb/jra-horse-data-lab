"""Read-only probe of official JRA host aliases for audited missing result pages."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jra_html_parser import fetch_result_html, parse_result_html  # noqa: E402

# Exact source URLs from the PDF/HTML coverage audit. No horse data is inferred.
AUDITED_URLS = (
    "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1007202601060820260329%2F8C",
    "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1010202602021020260628%2F72",
    "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202604090220261025%2F59",
    "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202604090420261025%2FC3",
)
OFFICIAL_HOSTS = ("www.jra.go.jp", "app.jra.jp", "sp.jra.jp")


def main() -> None:
    results = []
    for source in AUDITED_URLS:
        original = urlsplit(source)
        for host in OFFICIAL_HOSTS:
            probe_url = urlunsplit((original.scheme, host, original.path, original.query, ""))
            try:
                html = fetch_result_html(probe_url)
                rows = parse_result_html(html, source_url=probe_url)
                results.append({
                    "source_url": source,
                    "host": host,
                    "status": "success",
                    "runner_rows": len(rows),
                    "race": ({
                        "date": rows[0].get("date"),
                        "track": rows[0].get("track"),
                        "race_number": rows[0].get("race_number"),
                    } if rows else None),
                })
            except Exception as exc:  # diagnostics must continue across all host variants
                results.append({
                    "source_url": source,
                    "host": host,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                })

    print(json.dumps({
        "probe": "official_jra_host_aliases",
        "read_only": True,
        "data_files_modified": False,
        "host_count": len(OFFICIAL_HOSTS),
        "source_count": len(AUDITED_URLS),
        "results": results,
        "successful_variants": sum(item["status"] == "success" for item in results),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
