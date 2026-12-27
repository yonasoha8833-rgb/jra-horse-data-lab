"""Discover sibling JRA official race-result URLs from a verified result page.

Only same-site HTTPS accessS.html links carrying a CNAME are accepted.
The discovery step never parses or changes race data.
"""
from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlparse, urlunparse


JRA_RESULT_HOSTS = {"www.jra.go.jp", "sp.jra.jp", "app.jra.jp"}


def canonical_result_url(url: str) -> str:
    """Normalize query encoding and drop fragments for one URL per JRA result."""
    parsed = urlparse(url)
    query = urlencode(parse_qsl(parsed.query, keep_blank_values=True))
    return urlunparse(parsed._replace(query=query, fragment=""))


class _AnchorCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href")
        if isinstance(href, str) and href.strip():
            self.hrefs.append(href.strip())


def discover_result_urls(html: str, source_url: str) -> list[str]:
    """Return unique official sibling result URLs, excluding the seed URL."""
    source = urlparse(source_url)
    if (
        source.scheme != "https"
        or source.hostname not in JRA_RESULT_HOSTS
        or source.path != "/JRADB/accessS.html"
        or not parse_qs(source.query).get("CNAME")
    ):
        raise ValueError("Seed must be an HTTPS JRA official accessS result URL")

    parser = _AnchorCollector()
    parser.feed(html)
    discovered: list[str] = []
    seen = {canonical_result_url(source_url)}
    for href in parser.hrefs:
        candidate = canonical_result_url(urljoin(source_url, href))
        parsed = urlparse(candidate)
        if (
            parsed.scheme != "https"
            or parsed.hostname != source.hostname
            or parsed.path != "/JRADB/accessS.html"
            or not parse_qs(parsed.query).get("CNAME")
            or candidate in seen
        ):
            continue
        seen.add(candidate)
        discovered.append(candidate)
    return discovered
