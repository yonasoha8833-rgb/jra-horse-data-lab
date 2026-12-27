"""Discover sibling JRA official race-result URLs from a verified result page.

Only same-site HTTPS accessS.html links carrying a CNAME are accepted.
The discovery step never parses or changes race data.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlparse, urlunparse


JRA_RESULT_HOSTS = {"www.jra.go.jp", "sp.jra.jp", "app.jra.jp"}
RESULT_CNAME_RE = re.compile(
    r"^(?:pw|sw)01sde\\d{4}\\d{8}\\d{2}20\\d{6}/[A-Za-z0-9]+$"
)


def _is_result_cname_url(url: str) -> bool:
    values = parse_qs(urlparse(url).query).get("CNAME", [])
    return len(values) == 1 and bool(RESULT_CNAME_RE.fullmatch(values[0]))
RESULT_REFERENCE_RE = re.compile(
    r"""https://[^"'<>\s)]+/JRADB/accessS\.html\?[^"'<>\s)]+|(?<![A-Za-z0-9:/])(?:/|\./)?JRADB/accessS\.html\?[^"'<>\s)]+""",
    re.IGNORECASE,
)


def canonical_result_url(url: str) -> str:
    """Normalize query encoding and drop fragments for one URL per JRA result."""
    parsed = urlparse(url)
    query = urlencode(parse_qsl(parsed.query, keep_blank_values=True))
    return urlunparse(parsed._replace(query=query, fragment=""))


class _ReferenceCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.values: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        if tag.lower() == "a" and isinstance(values.get("href"), str):
            self.values.append(values["href"].strip())
        onclick = values.get("onclick")
        if isinstance(onclick, str) and onclick.strip():
            self.values.append(onclick.strip())


def _candidate_references(value: str) -> list[str]:
    """Extract literal result-page references from href or onclick attributes."""
    value = value.replace("\\/", "/")
    return RESULT_REFERENCE_RE.findall(value)


def discover_result_urls(html: str, source_url: str) -> list[str]:
    """Return unique official sibling result URLs, excluding the seed URL."""
    source = urlparse(source_url)
    if (
        source.scheme != "https"
        or source.hostname not in JRA_RESULT_HOSTS
        or source.path != "/JRADB/accessS.html"
        or not _is_result_cname_url(source_url)
    ):
        raise ValueError("Seed must be an HTTPS JRA official accessS result URL")

    parser = _ReferenceCollector()
    parser.feed(html)
    discovered: list[str] = []
    seen = {canonical_result_url(source_url)}
    for value in parser.values:
        for reference in _candidate_references(value):
            candidate = canonical_result_url(urljoin(source_url, reference))
            parsed = urlparse(candidate)
            if (
                parsed.scheme != "https"
                or parsed.hostname != source.hostname
                or parsed.path != "/JRADB/accessS.html"
                or not _is_result_cname_url(candidate)
                or candidate in seen
            ):
                continue
            seen.add(candidate)
            discovered.append(candidate)
    return discovered
