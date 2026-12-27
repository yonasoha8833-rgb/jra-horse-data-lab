"""Read-only inspection of how official JRA result pages expose sibling links."""
from __future__ import annotations

import html as html_lib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

# Make repository-root modules importable when this file is run from scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from discover_jra_html_catalog import select_seed_items
from jra_html_parser import fetch_result_html

CATALOG = Path("data/jra_html_catalog.json")
AUDIT = Path("data/pdf_html_coverage_audit.json")


class MarkupCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []
        self.onclick: list[str] = []
        self.form_actions: list[str] = []
        self.script_text: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs) -> None:
        attrs = dict(attrs)
        if tag.lower() == "a" and attrs.get("href"):
            self.hrefs.append(attrs["href"])
        if attrs.get("onclick"):
            self.onclick.append(attrs["onclick"])
        if tag.lower() == "form" and attrs.get("action"):
            self.form_actions.append(attrs["action"])
        if tag.lower() == "script":
            self._in_script = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script":
            self._in_script = False

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self.script_text.append(data)


def _official_candidates(values: list[str], source_url: str) -> list[str]:
    source_host = urlparse(source_url).hostname
    found = []
    seen = set()
    for value in values:
        value = html_lib.unescape(value).replace("\\/", "/")
        candidate = urljoin(source_url, value)
        parsed = urlparse(candidate)
        if (
            parsed.scheme == "https"
            and parsed.hostname == source_host
            and parsed.path == "/JRADB/accessS.html"
            and parse_qs(parsed.query).get("CNAME")
            and candidate not in seen
        ):
            seen.add(candidate)
            found.append(candidate)
    return found


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT.read_text(encoding="utf-8")) if AUDIT.exists() else {}
    target_dates = [
        row.get("date", "")
        for row in audit.get("missing_races", [])
        if row.get("status") == "not_in_html_catalog" and row.get("date")
    ]
    seeds = select_seed_items(catalog.get("items", []), 25, target_dates)
    reports = []
    for seed in seeds:
        url = seed["url"]
        try:
            source = fetch_result_html(url)
            parser = MarkupCollector()
            parser.feed(source)
            raw = html_lib.unescape(source).replace("\\/", "/")
            raw_refs = re.findall(
                r"""(?:https?:)?//[^"'<>\\s]*?/JRADB/accessS\\.html[^"'<>\\s]*""",
                raw,
                flags=re.IGNORECASE,
            )
            relative_refs = re.findall(
                r"""(?:/|\\./)?JRADB/accessS\\.html[^"'<>\\s]*""",
                raw,
                flags=re.IGNORECASE,
            )
            attr_values = parser.hrefs + parser.onclick + parser.form_actions
            script_values = parser.script_text
            attr_candidates = _official_candidates(attr_values, url)
            script_candidates = _official_candidates(
                re.findall(r"""['"]([^'"]*accessS\\.html[^'"]*)['"]""", "\\n".join(script_values)),
                url,
            )
            raw_candidates = _official_candidates(raw_refs + relative_refs, url)
            reports.append({
                "seed_url": url,
                "html_length": len(source),
                "anchor_count": len(parser.hrefs),
                "onclick_count": len(parser.onclick),
                "form_action_count": len(parser.form_actions),
                "script_chars": sum(map(len, script_values)),
                "raw_accesss_reference_count": len(raw_refs) + len(relative_refs),
                "anchor_or_attribute_official_candidates": len(attr_candidates),
                "script_official_candidates": len(script_candidates),
                "raw_official_candidates": len(raw_candidates),
                "candidate_examples": (attr_candidates + script_candidates + raw_candidates)[:5],
            })
        except Exception as exc:
            reports.append({"seed_url": url, "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps({
        "read_only": True,
        "seed_count": len(seeds),
        "target_gap_dates": len(target_dates),
        "reports": reports,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
