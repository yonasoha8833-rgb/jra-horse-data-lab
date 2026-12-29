"""Conservative parser and fetcher for JRA official HTML race-result pages.

Runner-level estimated last 3F and corner positions are kept separate from
race-level lap and closing-section times. Only HTTPS JRA result-page URLs are
accepted by the network fetcher; missing values are never inferred.
"""
from __future__ import annotations

from datetime import date
from html.parser import HTMLParser
import re
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.request import Request, urlopen
from typing import Any

# app.jra.jp serves some official result pages with sw01sde CNAME identifiers.
JRA_RESULT_HOSTS = {"www.jra.go.jp", "jra.jp", "sp.jra.jp", "app.jra.jp"}
MAX_HTML_BYTES = 5 * 1024 * 1024
TRACKS = ("札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉")
RESULT_STATUS_RE = re.compile(r"(競走中止|失格|中止|取消|除外)")
TIME_RE = re.compile(r"(?<![0-9])([0-9]{1,2}:[0-9]{2}[.．][0-9])")
NUMBER_RE = re.compile(r"[0-9０-９]+")


def _normalize(value: str) -> str:
    return re.sub(r"\s+", "", value or "")


def _ascii_digits(value: str) -> str:
    return value.translate(str.maketrans("０１２３４５６７８９", "0123456789"))


def _seconds(value: str | None) -> float | None:
    if not value:
        return None
    match = TIME_RE.search(_ascii_digits(value).replace("．", "."))
    if not match:
        return None
    minutes, seconds, tenth = re.fullmatch(r"(\d{1,2}):(\d{2})\.(\d)", match.group(1)).groups()
    if int(seconds) >= 60:
        return None
    return int(minutes) * 60 + int(seconds) + int(tenth) / 10


class _Cell:
    def __init__(self) -> None:
        self.text: list[str] = []
        self.alt: list[str] = []
        self.hrefs: list[str] = []


class _TableParser(HTMLParser):
    """Collect table rows without depending on JRA's CSS class names."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[_Cell]]] = []
        self.text_parts: list[str] = []
        self._table_depth = 0
        self._table_rows: list[list[_Cell]] | None = None
        self._row: list[_Cell] | None = None
        self._cell: _Cell | None = None

    def handle_starttag(self, tag: str, attrs) -> None:
        attrs = dict(attrs)
        if tag == "table":
            self._table_depth += 1
            if self._table_depth == 1:
                self._table_rows = []
        elif tag == "tr" and self._table_depth == 1:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = _Cell()
        elif tag == "a" and self._cell is not None:
            href = (attrs.get("href") or "").strip()
            if href:
                self._cell.hrefs.append(href)
        elif tag == "img" and self._cell is not None:
            alt = (attrs.get("alt") or "").strip()
            if alt:
                self._cell.alt.append(alt)
        elif tag in {"br", "li", "p"}:
            if self._cell is not None:
                self._cell.text.append(" ")

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        if self._cell is not None:
            self._cell.text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(self._cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._cell is not None:
                self._row.append(self._cell)
                self._cell = None
            if self._table_rows is not None:
                self._table_rows.append(self._row)
            self._row = None
        elif tag == "table" and self._table_depth > 0:
            self._table_depth -= 1
            if self._table_depth == 0 and self._table_rows is not None:
                self.tables.append(self._table_rows)
                self._table_rows = None


def _column(headers: list[str], *names: str) -> int | None:
    for index, header in enumerate(headers):
        normalized = _normalize(header)
        if any(name in normalized for name in names):
            return index
    return None


def _cell_text(row: list[_Cell], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return " ".join(" ".join(row[index].text).split())


def _cell_horse_profile_id(row: list[_Cell], index: int | None, source_url: str) -> str | None:
    if index is None or index >= len(row):
        return None
    for href in row[index].hrefs:
        absolute = urljoin(source_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme != "https" or parsed.hostname not in JRA_RESULT_HOSTS:
            continue
        if parsed.path != "/JRADB/accessU.html":
            continue
        cname = parse_qs(parsed.query).get("CNAME", [])
        if len(cname) == 1 and re.fullmatch(r"[A-Za-z0-9]+/[A-Za-z0-9]+", cname[0]):
            return cname[0]
    return None


def _cell_alt(row: list[_Cell], index: int | None) -> list[str]:
    if index is None or index >= len(row):
        return []
    return row[index].alt


def _compact_runner_details(value: str) -> dict[str, Any] | None:
    """Parse explicit runner details combined into one official JRA table cell."""
    text = _ascii_digits(" ".join((value or "").split())).translate(str.maketrans({"／": "/", "（": "(", "）": ")", "．": ".", "：": ":"}))
    pattern = re.compile(
        r"^(?P<name>.+?)\s*(?P<popularity>\d+)番人気\s*"
        r"(?P<sex>牡|牝|せん|セ)(?P<age>\d+)\s*/\s*"
        r"(?P<body_weight>\d{3})kg\s*"
        r"\((?P<body_change>[+＋−-]?\d+)\)\s*"
        r"(?P<jockey>.+?)\s*\((?P<carried>\d{2,3}(?:[.．]\d)?)\)\s*"
        r"(?P<trainer>.+?)\s*\((?P<region>栗東|美浦)\)\s*"
        r"(?P<time>\d{1,2}:\d{2}[.．]\d)"
        r"(?:\s*\((?P<margin>[^)]*)\))?\s*/\s*"
        r"(?P<last3f>\d{2}[.．]\d)$"
    )
    match = pattern.search(text)
    if not match:
        return None
    data = match.groupdict()
    change = data["body_change"].translate(str.maketrans({"＋": "+", "−": "-"}))
    return {
        "horse_name": data["name"].strip(),
        "popularity": int(data["popularity"]),
        "sex": "せん" if data["sex"] == "セ" else data["sex"],
        "age": int(data["age"]),
        "body_weight": int(data["body_weight"]),
        "body_weight_change": int(change),
        "jockey": data["jockey"].strip(),
        "weight_carried": float(data["carried"].replace("．", ".")),
        "trainer": data["trainer"].strip(),
        "finish_time": data["time"].replace("．", "."),
        "margin": data["margin"].strip() if data["margin"] else None,
        "individual_last3f": float(data["last3f"].replace("．", ".")),
    }


def _race_metadata(page_text: str) -> dict[str, Any]:
    # Keep a stable schema even when an official field is absent or invalid.
    result: dict[str, Any] = {
        "date": None,
        "track": None,
        "race_number": None,
        "surface": None,
        "distance": None,
        "going": None,
        "race_class": None,
        "race_lap_times": None,
        "race_last4f": None,
        "race_last3f": None,
    }
    date_match = re.search(r"(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日", page_text)
    if date_match:
        try:
            result["date"] = date(*map(int, date_match.groups())).isoformat()
        except ValueError:
            pass

    # JRA result pages place links for other meetings above the current race.
    # Restrict meeting/race/class extraction to the text at and after the dated
    # race heading so the first navigation link cannot be mistaken for the race.
    race_section = page_text[date_match.start():] if date_match else page_text
    meeting_match = re.search(r"\d+回\s*(" + "|".join(TRACKS) + r")\s*\d+日", race_section)
    if meeting_match:
        result["track"] = meeting_match.group(1)
    else:
        result["track"] = None

    race_match = re.search(r"(\d{1,2})\s*(?:レース|R)", race_section, re.IGNORECASE)
    if race_match and 1 <= int(race_match.group(1)) <= 12:
        result["race_number"] = int(race_match.group(1))

    # Official app.jra.jp pages use a compact form such as
    # "コース 1200m 芝・右"; older JRA pages use
    # "コース：1,200メートル（芝・右）".
    course_match = re.search(
        r"コース\s*[：:]?\s*([0-9０-９,，]+)\s*(?:メートル|ｍ|m)\s*[（(]?\s*(芝|ダート|障害|ダ)",
        page_text,
        re.IGNORECASE,
    )
    if not course_match:
        course_match = re.search(
            r"(芝|ダート|障害|ダ)\s*([0-9０-９,，]+)\s*メートル",
            page_text,
        )
        if course_match:
            surface, distance = course_match.groups()
        else:
            surface = distance = None
    else:
        distance, surface = course_match.groups()
    if surface:
        result["surface"] = {"ダ": "ダート"}.get(surface, surface)
    if distance:
        try:
            parsed_distance = int(_ascii_digits(distance).replace(",", "").replace("，", ""))
            if 1000 <= parsed_distance <= 5000:
                result["distance"] = parsed_distance
        except ValueError:
            pass

    going_match = re.search(r"(?:芝|ダート|ダ|障害)\s*[：:]?\s*(良|稍重|重|不良)", page_text)
    if going_match:
        result["going"] = going_match.group(1)

    # The class label belongs to the current race header, which ends at
    # the official course line. Do not scan the remainder of the page: it can
    # contain links or summaries for other races with different class labels.
    class_header_end = re.search(r"コース(?:\s*[：:]|\s+)", race_section)
    class_header = race_section[:class_header_end.start()] if class_header_end else ""
    # Current official pages may render class/age numerals as full-width digits.
    # Normalize only the explicit heading text before applying the class pattern.
    class_header = _ascii_digits(class_header)
    class_match = re.search(
        r"((?:(?:2歳|3歳|4歳|3歳以上|4歳以上)\s*)?(?:新馬|未勝利|1勝クラス|2勝クラス|3勝クラス|オープン))",
        class_header,
    )
    if class_match:
        result["race_class"] = " ".join(class_match.group(1).split())

    lap_match = re.search(
        r"ハロンタイム\s*[|｜:：]?\s*([0-9０-９]+[.．][0-9０-９]+(?:\s*[-―ー－]\s*[0-9０-９]+[.．][0-9０-９]+)+)",
        page_text,
    )
    if lap_match:
        laps = [
            float(_ascii_digits(value).replace("．", "."))
            for value in re.findall(r"[0-9０-９]+[.．][0-9０-９]+", lap_match.group(1))
        ]
        if all(5.0 <= value <= 30.0 for value in laps):
            result["race_lap_times"] = laps

    closing_match = re.search(
        r"上り\s*[|｜:：]?\s*4F\s*([0-9０-９]+[.．][0-9０-９]+)\s*[-―ー－]\s*3F\s*([0-9０-９]+[.．][0-9０-９]+)",
        page_text,
    )
    if closing_match:
        last4, last3 = (
            float(_ascii_digits(value).replace("．", "."))
            for value in closing_match.groups()
        )
        if 20.0 <= last4 <= 90.0 and 15.0 <= last3 <= 70.0:
            result["race_last4f"] = last4
            result["race_last3f"] = last3
    return result


def is_obstacle_result_page(html: str) -> bool:
    """Identify official obstacle result pages before runner-table parsing.

    Some JRA obstacle tables use merged cells that do not map to the flat-race
    column layout. Their explicit obstacle course metadata and average-1F
    header are sufficient to exclude the page without guessing runner data.
    """
    if not isinstance(html, str) or not html.strip():
        return False
    parser = _TableParser()
    parser.feed(html)
    page_text = " ".join(parser.text_parts)
    metadata = _race_metadata(page_text)
    has_average_1f_header = any(
        any("平均1F" in _normalize(" ".join(cell.text).strip()) for cell in row)
        for table in parser.tables
        for row in table[:3]
    )
    has_obstacle_class = re.search(r"障害\s*(?:2歳|3歳|4歳|一般)", html) is not None
    has_jump_race_name = "ジャンプ" in html and "障害" in html
    return metadata.get("surface") == "障害" or has_obstacle_class or has_jump_race_name or (
        has_average_1f_header and "障害" in page_text
    )


def parse_result_html(html: str, *, source_url: str = "") -> list[dict[str, Any]]:
    """Parse all runner rows from one JRA official race-result HTML page."""
    if not isinstance(html, str) or not html.strip():
        return []
    parser = _TableParser()
    parser.feed(html)
    page_text = " ".join(parser.text_parts)
    metadata = _race_metadata(page_text)

    for table_rows in parser.tables:
        header_index = None
        headers: list[str] = []
        for index, row in enumerate(table_rows):
            candidate = [" ".join(cell.text).strip() for cell in row]
            normalized = [_normalize(value) for value in candidate]
            if (
                _column(normalized, "着順") is not None
                and _column(normalized, "馬番") is not None
                and _column(normalized, "馬名") is not None
                and _column(normalized, "タイム") is not None
                # Flat-race result tables usually include the runner's estimated
                # last 3F. JRA obstacle-race tables may instead expose "平均1F"
                # and omit that column; accept the official runner identity and
                # finish-time columns, leaving individual_last3f explicitly null.
            ):
                header_index = index
                headers = normalized
                break
        if header_index is None:
            continue

        columns = {
            "finish": _column(headers, "着順"),
            "frame": _column(headers, "枠"),
            "horse_number": _column(headers, "馬番"),
            "horse_name": _column(headers, "馬名"),
            "sex_age": _column(headers, "性齢"),
            "weight_carried": _column(headers, "負担重量"),
            "jockey": _column(headers, "騎手名", "騎手"),
            "finish_time": _column(headers, "タイム"),
            "margin": _column(headers, "着差"),
            "corner": _column(headers, "コーナー通過順位", "通過順位"),
            "individual_last3f": _column(headers, "推定上り", "推定上がり", "上り（600", "上り(600", "上り"),
            "body_weight": _column(headers, "馬体重"),
            "trainer": _column(headers, "調教師名", "調教師"),
            "popularity": _column(headers, "単勝人気", "人気"),
        }
        records: list[dict[str, Any]] = []
        incomplete_rows = 0
        for row in table_rows[header_index + 1:]:
            number_text = _cell_text(row, columns["horse_number"])
            name_text = _cell_text(row, columns["horse_name"])
            if not number_text and not name_text:
                if any(_cell_text(row, index) for index in range(len(row))):
                    incomplete_rows += 1
                continue
            if not number_text or not name_text:
                incomplete_rows += 1
                continue
            number_match = NUMBER_RE.search(_ascii_digits(number_text))
            if not number_match:
                incomplete_rows += 1
                continue
            horse_number = int(number_match.group())
            if not 1 <= horse_number <= 18:
                incomplete_rows += 1
                continue

            finish_text = _cell_text(row, columns["finish"])
            status_match = RESULT_STATUS_RE.search(finish_text)
            finish_match = NUMBER_RE.search(_ascii_digits(finish_text))
            finish = int(finish_match.group()) if finish_match and not status_match else None
            if finish is not None and not 1 <= finish <= 18:
                finish = None
            if finish is None and status_match is None:
                incomplete_rows += 1

            time_text = _cell_text(row, columns["finish_time"])
            time_match = TIME_RE.search(_ascii_digits(time_text).replace("．", "."))
            finish_time = time_match.group(1).replace("．", ".") if time_match else None
            finish_seconds = _seconds(finish_time)

            last3f_text = _cell_text(row, columns["individual_last3f"])
            last3f_match = re.search(r"[0-9０-９]{2,3}[.．][0-9０-９]", last3f_text)
            individual_last3f = (
                float(_ascii_digits(last3f_match.group()).replace("．", "."))
                if last3f_match else None
            )
            # JRA may publish unusually high individual times for runners that
            # finish far behind (e.g. 60.2 or 88.3 after an abnormal gait).
            # Keep a broad plausibility guard without discarding those official values.
            if individual_last3f is not None and not 20.0 <= individual_last3f <= 120.0:
                individual_last3f = None

            corner_text = _cell_text(row, columns["corner"])
            corner_numbers = [int(_ascii_digits(value)) for value in NUMBER_RE.findall(corner_text)]
            corner_numbers = [value for value in corner_numbers if 1 <= value <= 18]
            corner_positions = "-".join(map(str, corner_numbers[:4])) if 2 <= len(corner_numbers) <= 4 else None

            sex_age_text = _cell_text(row, columns["sex_age"])
            sex_match = re.search(r"(牡|牝|セ|せん)", sex_age_text)
            age_match = NUMBER_RE.search(_ascii_digits(sex_age_text))
            weight_text = _cell_text(row, columns["weight_carried"])
            weight_match = re.search(r"[0-9０-９]{2,3}(?:[.．][0-9０-９])?", weight_text)
            body_text = _cell_text(row, columns["body_weight"])
            body_match = re.search(r"([0-9０-９]{3})\s*[（(]\s*([+＋−-]?[0-9０-９]+)\s*[）)]", body_text)
            popularity_text = _cell_text(row, columns["popularity"])
            popularity_match = NUMBER_RE.search(_ascii_digits(popularity_text))
            horse_name = re.sub(r"\\s+", "", name_text)
            horse_name = horse_name.replace("ブリンカー着用", "").strip()

            # Some official app.jra.jp pages combine all runner details in one cell.
            compact_details = None
            # Some app.jra.jp result tables split one runner summary across
            # four cells: horse/popularity, sex-age/body weight,
            # jockey/carried weight/trainer, and time/margin/last 3F.
            # Reassemble only those official adjacent fields before parsing.
            split_runner_details = " ".join(
                value for value in (
                    name_text,
                    _cell_text(row, columns["sex_age"]),
                    _cell_text(row, columns["jockey"]),
                    _cell_text(row, columns["finish_time"]),
                ) if value
            )
            detail_candidates = (
                # Prefer the horse-name cell itself: on compact single-cell
                # layouts every semantic column can point to the same cell.
                # Repeating that cell would make the trainer capture greedy.
                name_text,
                split_runner_details,
                _cell_text(row, columns["margin"]),
            )
            for detail_candidate in detail_candidates:
                compact_details = _compact_runner_details(detail_candidate)
                if compact_details:
                    break
            if compact_details:
                horse_name = compact_details["horse_name"]
                popularity_value = compact_details["popularity"]
                sex_value = compact_details["sex"]
                age_value = compact_details["age"]
                body_weight_value = compact_details["body_weight"]
                body_weight_change_value = compact_details["body_weight_change"]
                jockey_value = compact_details["jockey"]
                weight_carried_value = compact_details["weight_carried"]
                trainer_value = compact_details["trainer"]
                finish_time = compact_details["finish_time"]
                finish_seconds = _seconds(finish_time)
                margin_value = compact_details["margin"]
                individual_last3f = compact_details["individual_last3f"]
            else:
                popularity_value = int(_ascii_digits(popularity_match.group())) if popularity_match else None
                sex_value = sex_match.group(1) if sex_match else None
                age_value = int(_ascii_digits(age_match.group())) if age_match else None
                body_weight_value = int(body_match.group(1)) if body_match else None
                body_weight_change_value = int(_ascii_digits(body_match.group(2)).replace("＋", "+").replace("−", "-")) if body_match else None
                jockey_value = _cell_text(row, columns["jockey"]) or None
                weight_carried_value = float(_ascii_digits(weight_match.group()).replace("．", ".")) if weight_match else None
                trainer_value = _cell_text(row, columns["trainer"]) or None
                margin_value = _cell_text(row, columns["margin"]) or None

            records.append({
                **metadata,
                "frame": int(_ascii_digits(_cell_text(row, columns["frame"]))) if _cell_text(row, columns["frame"]).isdigit() else None,
                "horse_number": horse_number,
                "horse_name": horse_name,
                "horse_profile_id": _cell_horse_profile_id(row, columns["horse_name"], source_url),
                "sex": sex_value,
                "age": age_value,
                "weight_carried": weight_carried_value,
                "jockey": jockey_value,
                "finish": finish,
                "result_status": status_match.group(1) if status_match else None,
                "finish_time": finish_time,
                "finish_time_seconds": finish_seconds,
                "margin": margin_value,
                "corner_positions": corner_positions,
                "corner_3": corner_numbers[0] if len(corner_numbers) >= 1 else None,
                "corner_4": corner_numbers[1] if len(corner_numbers) >= 2 else None,
                "individual_last3f": individual_last3f,
                "body_weight": body_weight_value,
                "body_weight_change": body_weight_change_value,
                "trainer": trainer_value,
                "popularity": popularity_value,
                "blinkers": any("ブリンカー" in alt for cell in row for alt in cell.alt),
                "field_size": None,
                "source_url": source_url,
                "source_type": "jra_official_result_html",
                "extraction_status": "parsed_official_html",
            })
        if not records:
            continue
        numbers = [row["horse_number"] for row in records]
        warnings = []
        if len(numbers) != len(set(numbers)):
            warnings.append("duplicate_horse_number")
        if incomplete_rows:
            warnings.append(f"incomplete_runner_rows:{incomplete_rows}")
        # Only expose a field size when every non-empty row in the official
        # result table was parsed. Otherwise downstream complete-field scoring
        # must not treat the partial table as a complete race.
        field_size = len(records) if not warnings else None
        for record in records:
            record["field_size"] = field_size
            record["race_validation_warnings"] = warnings.copy()
        return records
    return []


def read_limited_html(response, max_bytes: int = MAX_HTML_BYTES) -> bytes:
    """Read a response with a hard byte cap, including streams without a length."""
    raw_length = response.headers.get("Content-Length")
    if raw_length is not None:
        try:
            length = int(raw_length)
        except (TypeError, ValueError):
            raise ValueError("Invalid Content-Length header")
        if length < 0:
            raise ValueError("Invalid negative Content-Length header")
        if length > max_bytes:
            raise ValueError(f"HTML exceeds size limit ({max_bytes} bytes)")
    body = response.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise ValueError(f"HTML exceeds size limit ({max_bytes} bytes)")
    return body


def _validate_result_url(url: str) -> None:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in JRA_RESULT_HOSTS
        or parsed.path != "/JRADB/accessS.html"
        or not parse_qs(parsed.query).get("CNAME")
        or parsed.username is not None
        or parsed.password is not None
    ):
        diagnostic = (
            f"scheme={parsed.scheme!r}, host={parsed.hostname!r}, "
            f"path={parsed.path!r}, query_keys={sorted(parse_qs(parsed.query))!r}"
        )
        raise ValueError(
            "Only HTTPS JRA official accessS result-page URLs are allowed "
            f"({diagnostic})"
        )


def fetch_result_html(url: str) -> str:
    """Fetch a size-limited official JRA HTML result page and return decoded text."""
    _validate_result_url(url)
    request = Request(url, headers={"User-Agent": "JRA-Horse-Data-Lab/1.0"})
    with urlopen(request, timeout=30) as response:
        final_url = response.geturl()
        _validate_result_url(final_url)
        content_type = response.headers.get("Content-Type", "").lower()
        if content_type and "html" not in content_type:
            raise ValueError("JRA result response is not HTML")
        body = read_limited_html(response)
        charset_match = re.search(r"charset\s*=\s*[\"']?\s*([a-zA-Z0-9._-]+)", content_type, re.I)
        if charset_match:
            charset = charset_match.group(1)
        else:
            # JRA result pages declare Shift_JIS in a meta tag even when the
            # HTTP Content-Type header omits its charset parameter.
            meta_charset = re.search(
                rb"charset\s*=\s*[\"']?\s*([a-zA-Z0-9._-]+)",
                body[:4096],
                re.I,
            )
            charset = meta_charset.group(1).decode("ascii") if meta_charset else "utf-8"
        try:
            return body.decode(charset, errors="replace")
        except LookupError:
            return body.decode("utf-8", errors="replace")


def _runner_table_diagnostic(html: str) -> str:
    """Summarize bounded page and table structure when no runner table is found."""
    parser = _TableParser()
    parser.feed(html)
    previews = []
    for table_index, rows in enumerate(parser.tables[:5], start=1):
        row_previews = []
        for row in rows[:3]:
            cells = [_normalize(" ".join(cell.text).strip())[:32] for cell in row[:18]]
            row_previews.append([value for value in cells if value])
        previews.append({"table": table_index, "rows": len(rows), "preview": row_previews})

    title_match = re.search(r"<title\b[^>]*>(.*?)</title\s*>", html, re.I | re.S)
    title = re.sub(r"<[^>]+>", " ", title_match.group(1)) if title_match else ""
    title = " ".join(title.split())[:120]
    text_preview = " ".join(" ".join(parser.text_parts).split())[:300]
    page_flags = {
        "scripts": len(re.findall(r"<script\b", html, re.I)),
        "forms": len(re.findall(r"<form\b", html, re.I)),
        "iframes": len(re.findall(r"<iframe\b", html, re.I)),
        "body_tags": len(re.findall(r"<body\b", html, re.I)),
    }
    return (
        f"html_chars={len(html)}; title={title!r}; "
        f"text_preview={text_preview!r}; page_flags={page_flags!r}; "
        f"tables={len(parser.tables)}; table_previews={previews!r}"
    )


def fetch_and_parse_result(url: str) -> list[dict[str, Any]]:
    """Fetch and parse one official JRA result page."""
    html = fetch_result_html(url)
    rows = parse_result_html(html, source_url=url)
    if not rows:
        raise ValueError(
            "No official runner table recognized; "
            + _runner_table_diagnostic(html)
        )
    return rows
