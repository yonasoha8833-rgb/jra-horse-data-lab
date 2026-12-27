"""Discover official JRA flat-race result URLs through monthly index pages.

Only URLs explicitly returned by official JRA pages are added to the catalog.
This script does not parse runner data or infer race metadata.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

from jra_html_catalog_discovery import _is_result_cname_url, canonical_result_url

ROOT = "https://www.jra.go.jp"
ACCESS_URL = ROOT + "/JRADB/accessS.html"
CATALOG = Path("data/jra_html_catalog.json")
AUDIT = Path("data/pdf_html_coverage_audit.json")
MAX_HTML_BYTES = 5 * 1024 * 1024
ACTION_CNAME_RE = re.compile(
    r"""doAction\(['"]/?JRADB/accessS\.html['"]\s*,\s*['"]([^'"]+)['"]\)"""
)
MONTH_DIGIT_RE = re.compile(r'''objParam\["(\d{4})"\]\s*=\s*"([0-9A-F]{2})"''')


def decode_jra_html(body: bytes) -> str:
    """Decode JRA HTML, preferring its declared charset and then Shift-JIS."""
    head = body[:4096]
    match = re.search(rb"""charset\s*=\s*["']?([A-Za-z0-9._-]+)""", head, re.I)
    charset = match.group(1).decode("ascii") if match else "shift_jis"
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("shift_jis", errors="replace")


def fetch_cname_page(cname: str) -> str:
    """POST one CNAME to the official JRA result endpoint."""
    request = Request(
        ACCESS_URL,
        data=urlencode({"cname": cname}).encode("ascii"),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "JRA-Horse-Data-Lab/1.0",
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        final = urlparse(response.geturl())
        if final.scheme != "https" or final.hostname != "www.jra.go.jp" or final.path != "/JRADB/accessS.html":
            raise ValueError("JRA CNAME response redirected outside the official result endpoint")
        body = response.read(MAX_HTML_BYTES + 1)
    if len(body) > MAX_HTML_BYTES:
        raise ValueError("JRA CNAME response exceeded the HTML size limit")
    return decode_jra_html(body)


def is_parameter_error(html: str) -> bool:
    return bool(re.search(r"<title>\s*パラメータエラー", html))


def load_month_digits(fetch_page=fetch_cname_page) -> dict[str, str]:
    html = fetch_page("pw01skl00999999/B3")
    return {month: digit for month, digit in MONTH_DIGIT_RE.findall(html)}


def target_months(target_dates: list[str]) -> list[str]:
    months = set()
    for value in target_dates:
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            continue
        months.add(parsed.strftime("%Y%m"))
    return sorted(months)


def build_month_cnames(yyyymm: str, digit: str, current_year: int) -> list[str]:
    if not re.fullmatch(r"20\d{2}(0[1-9]|1[0-2])", yyyymm):
        raise ValueError("Invalid JRA target month")
    if not re.fullmatch(r"[0-9A-F]{2}", digit):
        raise ValueError("Invalid JRA monthly check digit")
    prefix = "00" if int(yyyymm[:4]) == current_year else "10"
    fallback = "10" if prefix == "00" else "00"
    return [
        f"pw01skl{prefix}{yyyymm}/{digit}",
        f"pw01skl{fallback}{yyyymm}/{digit}",
    ]


def extract_day_cnames(html: str) -> list[str]:
    found = []
    seen = set()
    for cname in ACTION_CNAME_RE.findall(html):
        if "pw01srl" in cname and cname not in seen:
            seen.add(cname)
            found.append(cname)
    return found


class _HrefCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        href = values.get("href")
        if tag.lower() == "a" and isinstance(href, str):
            self.hrefs.append(href.strip())


def extract_official_race_urls(html: str, page_url: str = ACCESS_URL) -> list[str]:
    parser = _HrefCollector()
    parser.feed(html)
    found = []
    seen = set()
    for href in parser.hrefs:
        candidate = canonical_result_url(urljoin(page_url, href))
        parsed = urlparse(candidate)
        if (
            parsed.scheme == "https"
            and parsed.hostname == "www.jra.go.jp"
            and parsed.path == "/JRADB/accessS.html"
            and _is_result_cname_url(candidate)
            and candidate not in seen
        ):
            seen.add(candidate)
            found.append(candidate)
    return found


def discover_month_urls(
    dates: list[str],
    *,
    fetch_page=fetch_cname_page,
    current_year: int | None = None,
    max_day_pages: int = 80,
) -> dict:
    """Return verified race URLs and diagnostics for the months containing gaps."""
    months = target_months(dates)
    if not months:
        return {
            "target_months": [],
            "month_pages": 0,
            "day_pages": 0,
            "race_urls": [],
            "failures": [],
        }
    year_now = current_year or date.today().year
    failures = []
    digits = load_month_digits(fetch_page)
    day_cnames: list[str] = []
    month_pages = 0
    for month in months:
        digit = digits.get(month[2:])
        if not digit:
            failures.append({"month": month, "error": "No official JRA monthly check digit"})
            continue
        month_html = ""
        for cname in build_month_cnames(month, digit, year_now):
            try:
                candidate = fetch_page(cname)
                if not is_parameter_error(candidate):
                    month_html = candidate
                    month_pages += 1
                    break
            except Exception as exc:
                failures.append({"month_cname": cname, "error": f"{type(exc).__name__}: {exc}"})
        if not month_html:
            failures.append({"month": month, "error": "No valid official monthly index page"})
            continue
        for cname in extract_day_cnames(month_html):
            if cname not in day_cnames:
                day_cnames.append(cname)

    race_urls = []
    seen_urls = set()
    day_pages = 0
    for cname in day_cnames[:max_day_pages]:
        try:
            html = fetch_page(cname)
            day_pages += 1
            for url in extract_official_race_urls(html):
                if url not in seen_urls:
                    seen_urls.add(url)
                    race_urls.append(url)
        except Exception as exc:
            failures.append({"day_cname": cname, "error": f"{type(exc).__name__}: {exc}"})
    if len(day_cnames) > max_day_pages:
        failures.append({
            "error": "Day-page limit reached",
            "remaining_day_pages": len(day_cnames) - max_day_pages,
        })
    return {
        "target_months": months,
        "month_pages": month_pages,
        "day_pages": day_pages,
        "race_urls": race_urls,
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-day-pages", type=int, default=80)
    args = parser.parse_args()
    if args.max_day_pages < 1:
        raise SystemExit("--max-day-pages must be positive")
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT.read_text(encoding="utf-8")) if AUDIT.exists() else {}
    dates = [
        row.get("date", "")
        for row in audit.get("missing_races", [])
        if isinstance(row, dict)
        and row.get("status") == "not_in_html_catalog"
        and row.get("date")
    ]
    result = discover_month_urls(dates, max_day_pages=args.max_day_pages)
    known = {
        canonical_result_url(str(item["url"]))
        for item in catalog.get("items", [])
        if isinstance(item, dict) and item.get("url")
    }
    added = [
        {"label": "JRA official result page discovered via monthly index (race metadata not asserted)", "url": url}
        for url in result["race_urls"]
        if url not in known
    ]
    if added:
        catalog["items"].extend(added)
        CATALOG.write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({
        "target_months": result["target_months"],
        "month_pages": result["month_pages"],
        "day_pages": result["day_pages"],
        "verified_race_urls": len(result["race_urls"]),
        "added_to_catalog": len(added),
        "catalog_count": len(catalog.get("items", [])),
        "failures": result["failures"],
        "runner_data_modified": False,
        "race_metadata_inferred": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
