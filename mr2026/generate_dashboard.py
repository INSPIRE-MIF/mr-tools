"""
Generate the country dashboard (e.g. IT.html) from country_dashboard.html.

The country is read from metadata/download_state.json, written by
0_download_csw_iso19139.py. A copy of the template country_dashboard.html is
created in the folder results/ with the name <COUNTRY>.html (for example
results/IT.html after the harvest of Italy) and its placeholders are replaced with the values computed by the
other scripts:

    #COUNTRY_NAME#          full name of the country of the harvest (from the
                            code of countries_config.csv, see country_flags.py)
    #COUNTRY_ENDPOINT#      endpoint URL                      (summary.xlsx B1)
    #COUNTRY_DATE_HARVEST#  date/time of the harvest          (summary.xlsx B2)
    #NUM_DATASET#           records with scope code "dataset" (counted in metadata/)
    #NUM_SERIES#            records with scope code "series"  (counted in metadata/)
    #NUM_SERVICES#          records with scope code "service" (counted in metadata/)
    #DSi_1_1# ... #DSi_1_5# indicators DSi1.1 - DSi1.5        (summary.xlsx B7 - B11)
    #COUNTRY_EXCEL#         name of the workbook saved by save_summary.py, used
                            by the Download button (#COUNTRY_EXCEL#.xlsx -> IT.xlsx)

The stars of the DSi2, NSi2 and NSi4 indicators are also set, from the
percentage of each indicator (summary.xlsx B18 - B21 for DSi2, DSi2.1, DSi2.2,
DSi2.3; B24 - B26 for NSi2, NSi2.1, NSi2.2; B29 - B33 for NSi4, NSi4.1, NSi4.2,
NSi4.3, NSi4.4). Every indicator always shows 5 stars, some full and the
others empty (outline only):

    0%  <= X < 10%    0 full stars
    10% <= X < 30%    1 full star
    30% <= X < 50%    2 full stars
    50% <= X < 70%    3 full stars
    70% <= X < 90%    4 full stars
    90% <= X <= 100%  5 full stars

The percentage shown in the tooltip of the stars (and in the hidden value
next to them) is updated too. The full and the empty star are the SVGs
already present in the template.

The trend icon below every DSi1, DSi2, NSi2 and NSi4 indicator compares the
new value X with the value Y of the previous year, read from
mr_2025_results.xlsx (row of the country):

    change >= +10           arrow up
    change <= -10           arrow down
    -10 < change < +10      equals
    no X or no Y            "-"

For the DSi1 indicators (numbers of records) the change is relative,
(X - Y) / Y * 100; for the other indicators (percentages) it is in
percentage points, X - Y. These are the meanings of the tooltips of the
template. The comparison is also printed at the end of the run.

The flag next to the country name is replaced with the flag of the country
(see country_flags.py). Only the image changes: the <img> keeps its CSS class
(country-icon-md), so the flag has the same size as in the template.

The template is never modified. Only the Python standard library is used.

It has to run after the indicator scripts (1_ ... 5_), because the DSi values
are read from summary.xlsx. The copy is made only when the metadata download
is complete: with an interrupted download the figures would be partial.

Usage:
    python generate_dashboard.py
"""

import base64
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

from country_flags import builtin_flag_svg, country_info
from display_results import read_cells


# ============================================================
# CONFIGURATION
# ============================================================

TEMPLATE_FILE = Path("country_dashboard.html")

# Folder receiving the country dashboard (created if missing). It is the
# same folder where save_summary.py saves <COUNTRY>.xlsx, so the relative
# link of the "Download" button (IT.xlsx) works.
RESULTS_DIR = Path("results")

SUMMARY_FILE = Path("summary.xlsx")

# Records harvested by 0_download_csw_iso19139.py.
INPUT_DIR = Path("metadata")

# Progress file of 0_download_csw_iso19139.py (holds the country).
STATE_FILE = INPUT_DIR / "download_state.json"

# Cells of summary.xlsx (first sheet).
ENDPOINT_CELL = "B1"
DATE_CELL = "B2"
DSI_CELLS = {
    "#DSi_1_1#": "B7",
    "#DSi_1_2#": "B8",
    "#DSi_1_3#": "B9",
    "#DSi_1_4#": "B10",
    "#DSi_1_5#": "B11",
}

# Text written when a value is not available.
NOT_AVAILABLE = "n/a"

# Shown instead of the stars when an indicator has no value (same text
# as the template, e.g. NSi4.x when there is no service of that type).
NOT_AVAILABLE_TEXT = "Not available"

# Indicators shown with stars: CSS class prefix used in the template
# (<span class="... DSi_2_0_rating">) -> cell of summary.xlsx.
STAR_INDICATORS = {
    "DSi_2_0": "B18",  # DSi2
    "DSi_2_1": "B19",  # DSi2.1
    "DSi_2_2": "B20",  # DSi2.2
    "DSi_2_3": "B21",  # DSi2.3
    "NSi_2_0": "B24",  # NSi2
    "NSi_2_1": "B25",  # NSi2.1
    "NSi_2_2": "B26",  # NSi2.2
    "NSi_4_0": "B29",  # NSi4
    "NSi_4_1": "B30",  # NSi4.1
    "NSi_4_2": "B31",  # NSi4.2
    "NSi_4_3": "B32",  # NSi4.3
    "NSi_4_4": "B33",  # NSi4.4
}

# Number of stars shown for each indicator (full + empty).
TOTAL_STARS = 5

# (lower bound in %, full stars): the first row whose bound is <= X applies.
STAR_RULES = (
    (90, 5),   # 90% <= X <= 100%
    (70, 4),   # 70% <= X < 90%
    (50, 3),   # 50% <= X < 70%
    (30, 2),   # 30% <= X < 50%
    (10, 1),   # 10% <= X < 30%
    (0, 0),    # 0%  <= X < 10%
)

# A star icon of the template. data-prefix is "fas" for a full star and
# "far" for an empty one (outline only).
STAR_SVG_RE = re.compile(
    r'<svg class="svg-inline--fa fa-star [^>]*?data-prefix=(fas|far)[^>]*>.*?</svg>',
    re.DOTALL,
)

GMD_NAMESPACE = "http://www.isotc211.org/2005/gmd"
NS = {"gmd": GMD_NAMESPACE}

# Characters that cannot be used in a file name.
UNSAFE_CHARACTERS = re.compile(r'[<>:"/\\|?*\s]')

# ------------------------------------------------------------
# Comparison with the previous year (trend arrows)
# ------------------------------------------------------------

# Results of the previous monitoring: first sheet, row 1 = indicator
# names (DSi1.1, ..., NSi4.4), column A = country code, one row per country.
PREVIOUS_RESULTS_FILE = Path("mr_2025_results.xlsx")

# Codes of countries_config.csv that have a different code in the
# previous results. Codes not listed here are looked up as they are.
# The Belgian catalogues (BE-GEO, BE-GEOBRU, BE-VLAANDEREN, BE-WALLONIE)
# are in the second sheet of the previous results, identified only by an
# endpoint UUID: map them here when the UUID of each catalogue is known
# (not supported yet), until then they show "-".
PREVIOUS_YEAR_CODES = {
    # "NEW_CODE": "OLD_CODE",
}

# Indicators with a trend arrow: CSS class prefix used in the template
# (<p class="h5 text-center DSi_1_1_trend">) -> (indicator name in the
# previous results, cell of summary.xlsx, kind of comparison).
#   "count"   : DSi1.x are numbers; the change is relative,
#               (X - Y) / Y * 100
#   "percent" : the other indicators are percentages; the change is in
#               percentage points, X - Y
TREND_INDICATORS = {
    "DSi_1_1": ("DSi1.1", "B7", "count"),
    "DSi_1_2": ("DSi1.2", "B8", "count"),
    "DSi_1_3": ("DSi1.3", "B9", "count"),
    "DSi_1_4": ("DSi1.4", "B10", "count"),
    "DSi_1_5": ("DSi1.5", "B11", "count"),
    "DSi_2_0": ("DSi2", "B18", "percent"),
    "DSi_2_1": ("DSi2.1", "B19", "percent"),
    "DSi_2_2": ("DSi2.2", "B20", "percent"),
    "DSi_2_3": ("DSi2.3", "B21", "percent"),
    "NSi_2_0": ("NSi2", "B24", "percent"),
    "NSi_2_1": ("NSi2.1", "B25", "percent"),
    "NSi_2_2": ("NSi2.2", "B26", "percent"),
    "NSi_4_0": ("NSi4", "B29", "percent"),
    "NSi_4_1": ("NSi4.1", "B30", "percent"),
    "NSi_4_2": ("NSi4.2", "B31", "percent"),
    "NSi_4_3": ("NSi4.3", "B32", "percent"),
    "NSi_4_4": ("NSi4.4", "B33", "percent"),
}

# Change (in % or percentage points) from which an arrow is shown:
#   change >= +10            arrow up
#   change <= -10            arrow down
#   -10 < change < +10       equals
TREND_THRESHOLD = 10

# Icons (Font Awesome SVGs, the same as in the template).
TREND_ICONS = {
    "up": (
        '<svg class="svg-inline--fa fa-arrow-up fa-w-14 fa-xs text-primary" '
        'aria-hidden="true" focusable="false" data-prefix="fas" '
        'data-icon="arrow-up" role="img" xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 448 512" data-fa-i2svg=""><path fill="currentColor" '
        'd="M34.9 289.5l-22.2-22.2c-9.4-9.4-9.4-24.6 0-33.9L207 39c9.4-9.4 '
        '24.6-9.4 33.9 0l194.3 194.3c9.4 9.4 9.4 24.6 0 33.9L413 289.4c-9.5 '
        '9.5-25 9.3-34.3-.4L264 168.6V456c0 13.3-10.7 24-24 24h-32c-13.3 '
        '0-24-10.7-24-24V168.6L69.2 289.1c-9.3 9.8-24.8 10-34.3.4z"></path></svg>'
    ),
    "down": (
        '<svg class="svg-inline--fa fa-arrow-down fa-w-14 fa-xs text-primary" '
        'aria-hidden="true" focusable="false" data-prefix="fas" '
        'data-icon="arrow-down" role="img" xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 448 512" data-fa-i2svg=""><path fill="currentColor" '
        'd="M413.1 222.5l22.2 22.2c9.4 9.4 9.4 24.6 0 33.9L241 473c-9.4 9.4-24.6 '
        '9.4-33.9 0L12.7 278.6c-9.4-9.4-9.4-24.6 0-33.9l22.2-22.2c9.5-9.5 25-9.3 '
        '34.3.4L184 343.4V56c0-13.3 10.7-24 24-24h32c13.3 0 24 10.7 24 '
        '24v287.4l114.8-120.5c9.3-9.8 24.8-10 34.3-.4z"></path></svg>'
    ),
    "equal": (
        '<svg class="svg-inline--fa fa-equals fa-w-14 fa-xs text-primary" '
        'aria-hidden="true" focusable="false" data-prefix="fas" '
        'data-icon="equals" role="img" xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 448 512" data-fa-i2svg=""><path fill="currentColor" '
        'd="M416 304H32c-17.67 0-32 14.33-32 32v32c0 17.67 14.33 32 32 32h384c17.67 '
        '0 32-14.33 32-32v-32c0-17.67-14.33-32-32-32zm0-192H32c-17.67 0-32 '
        '14.33-32 32v32c0 17.67 14.33 32 32 32h384c17.67 0 32-14.33 '
        '32-32v-32c0-17.67-14.33-32-32-32z"></path></svg>'
    ),
}

# Tooltips of the arrows (same wording as the template).
TREND_TITLES = {
    ("count", "up"): "The value of this indicator increased of at least 10% of the value in the previous year",
    ("count", "down"): "The value of this indicator decreased of at least 10% of the value in the previous year",
    ("count", "equal"): "The value of this indicator increased or decreased of less than 10% of the value in the previous year",
    ("percent", "up"): "The value of this indicator increased of at least 10% (10 percentage points) compared to the value in the previous year",
    ("percent", "down"): "The value of this indicator decreased of at least 10% (10 percentage points) compared to the value in the previous year",
    ("percent", "equal"): "The value of this indicator increased or decreased of less than 10% (10 percentage points) compared to the value in the previous year",
}

# Shown when there is no value to compare (as in the template).
NO_TREND = "-"

# Link of the "Download" button: #COUNTRY_EXCEL#.xlsx -> IT.xlsx.
EXCEL_PLACEHOLDER = "#COUNTRY_EXCEL#"

# Fallback for a template without the placeholder: the .xlsx link that
# wraps the button with id=downloadReport (e.g. <a href="AT.xlsx">).
EXCEL_LINK_RE = re.compile(
    r'(<a\s+href=")[^"/]*(\.xlsx"\s*>\s*<button\b[^>]*\bid=downloadReport\b)'
)

# Optional exact flags: flags/<key>.svg replaces the built-in drawing.
FLAGS_DIR = Path("flags")

# Flag image of the template: <span id=country-flag><img src="data:..." ...>
FLAG_IMG_RE = re.compile(
    r'(<span id=country-flag>\s*<img\b[^>]*?\bsrc=")[^"]*(")([^>]*>)'
)


# ============================================================
# READ THE VALUES
# ============================================================

def read_state():

    try:

        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))

    except (OSError, ValueError):

        return None

    return state if isinstance(state, dict) else None


def get_scope_code(xml_file):
    """Resource type of a record (same rule as 1_calculate_DSi1.1.py)."""

    try:

        root = ET.parse(xml_file).getroot()

    except (ET.ParseError, OSError) as error:

        print(f"  WARNING: cannot parse {xml_file.name}: {error}")

        return None

    scope_code = root.find(".//gmd:hierarchyLevel/gmd:MD_ScopeCode", NS)

    if scope_code is None:
        return None

    value = scope_code.attrib.get("codeListValue")

    return value.strip() if value else None


def count_resource_types(input_dir):
    """Return {"dataset": n, "series": n, "service": n} for the records."""

    counts = {"dataset": 0, "series": 0, "service": 0}

    for xml_file in sorted(input_dir.rglob("*.xml")):

        # The capabilities document is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        scope = get_scope_code(xml_file)

        if scope in counts:
            counts[scope] += 1

    return counts


def cell_text(cells, cell):
    """Text of a cell of summary.xlsx, or None when it is empty."""

    value = cells.get(cell)

    # read_cells returns strings or numbers, empty cells as "".
    if value is None:
        return None

    if isinstance(value, float) and value.is_integer():
        value = int(value)

    value = str(value).strip()

    return value or None


# ============================================================
# TREND (comparison with the previous year)
# ============================================================

def read_previous_results(path, code):
    """
    Return ({indicator name: value text}, row code) for the country in
    the previous results, ({}, None) when the file or the country is
    not found. code is a code of countries_config.csv.
    """

    if not path.exists():

        print(f"WARNING: {path} not found: no comparison with the previous year.")

        return {}, None

    try:

        cells = read_cells(str(path))

    except Exception as error:  # damaged or locked workbook

        print(f"WARNING: cannot read {path}: {error}. No comparison with the previous year.")

        return {}, None

    previous_code = PREVIOUS_YEAR_CODES.get(code, code)

    # Header: column letter -> indicator name.
    header = {}
    rows = {}

    for ref, value in cells.items():

        match = re.fullmatch(r"([A-Z]+)(\d+)", ref)

        if not match:
            continue

        column, row = match.group(1), int(match.group(2))

        if row == 1:
            header[column] = str(value).strip()
        elif column == "A" and str(value).strip():
            rows[str(value).strip().upper()] = row

    row = rows.get(previous_code.upper())

    if row is None:

        print(
            f"WARNING: {previous_code} not found in {path}: "
            "no comparison with the previous year."
        )

        return {}, None

    values = {
        name: cell_text(cells, f"{column}{row}")
        for column, name in header.items()
        if column != "A"
    }

    return values, previous_code


def trend_direction(current, previous, kind):
    """
    "up", "down" or "equal" for the change from previous to current, or
    (None, None) when one of the two values is missing. Return
    (direction, change), change is in % ("count") or in percentage
    points ("percent").
    """

    if current is None or previous is None:
        return None, None

    if kind == "count":

        if previous == 0:

            # No relative change from 0: any new record is an increase.
            change = 0.0 if current == 0 else float("inf")

        else:

            change = (current - previous) / previous * 100

    else:

        change = current - previous

    # Round away floating point noise (e.g. 9.999999999999998).
    change = round(change, 6) if change != float("inf") else change

    if change >= TREND_THRESHOLD:
        return "up", change

    if change <= -TREND_THRESHOLD:
        return "down", change

    return "equal", change


def set_trends(content, cells, previous):
    """
    Set the trend icon of the indicators in TREND_INDICATORS: arrow up,
    arrow down or equals, with the matching tooltip, or "-" when there
    is no value to compare. Return (content, shown), shown maps the
    indicator class to (current, previous, change, direction).
    """

    shown = {}

    for name, (indicator, cell, kind) in TREND_INDICATORS.items():

        current_text = cell_text(cells, cell)
        previous_text = previous.get(indicator)

        direction, change = trend_direction(
            parse_percent(current_text), parse_percent(previous_text), kind
        )

        # The trend paragraph: <p class="h5 text-center X_trend" ...>
        # holding either the icon (<div ...><svg/></div><p></p>) or "-".
        pattern = re.compile(
            r'(<p class="[^"]*\b' + name + r'_trend"([^>]*)>)'
            r'(?:<div\b[^>]*>.*?</div><p></p>|[^<]*</p>)',
            re.DOTALL,
        )

        def replace(match):

            opening, attributes = match.group(1), match.group(2)

            if direction is None:
                return opening + NO_TREND + "</p>"

            # A <div> is not allowed inside a <p>: the script of the
            # template puts it back thanks to data-sf-nesting-track-id
            # (see set_stars). Reuse the id of the paragraph, or add one.
            track = re.search(r"data-sf-nesting-track-id=([^\s>]+)", attributes)

            if track:

                track_id = track.group(1)

            else:

                track_id = f"dashboard_{name}_trend"

                opening = opening[:-1] + f" data-sf-nesting-track-id={track_id}>"

            title = html.escape(TREND_TITLES[(kind, direction)], quote=True)

            return (
                opening
                + '<div title data-toggle=tooltip data-placement=bottom '
                + f'data-original-title="{title}" '
                + f"data-sf-nesting-track-id={track_id}.1>"
                + TREND_ICONS[direction]
                + "</div><p></p>"
            )

        content, count = pattern.subn(replace, content, count=1)

        if not count:

            print(f"WARNING: trend of {name} not found in {TEMPLATE_FILE}.")

            continue

        shown[name] = (indicator, current_text, previous_text, change, direction)

    return content, shown


# ============================================================
# EXCEL LINK
# ============================================================

def excel_file_name(country):
    """
    Name of the workbook written by save_summary.py for the country,
    without extension. The same rule is used, so the link always points
    to the file that save_summary.py creates (IT -> IT.xlsx).
    """

    return UNSAFE_CHARACTERS.sub("_", country)


def set_excel_link(content, country):
    """
    Point the "Download" button to <COUNTRY>.xlsx.

    The placeholder #COUNTRY_EXCEL# is replaced with the code. When the
    template has no placeholder (older version with a fixed name such as
    href="AT.xlsx"), the .xlsx link of the Download button is replaced.
    Return (content, how), how is None when nothing was changed.
    """

    # The code is used in a URL: percent-encode anything unusual.
    name = quote(excel_file_name(country))

    if EXCEL_PLACEHOLDER in content:

        return content.replace(EXCEL_PLACEHOLDER, name), "placeholder"

    content, count = EXCEL_LINK_RE.subn(
        lambda match: match.group(1) + name + match.group(2),
        content,
        count=1,
    )

    return content, ("download button" if count else None)


# ============================================================
# FLAG
# ============================================================

def flag_svg(key):
    """
    SVG of the flag: flags/<key>.svg when it exists, otherwise the
    built-in drawing of country_flags.py. Return (svg, source) or
    (None, None).
    """

    if not key:
        return None, None

    custom = FLAGS_DIR / f"{key}.svg"

    if custom.is_file():

        try:

            return custom.read_text(encoding="utf-8"), str(custom)

        except (OSError, UnicodeDecodeError) as error:

            print(f"WARNING: cannot read {custom}: {error}. Built-in flag used.")

    svg = builtin_flag_svg(key)

    return (svg, "built-in") if svg else (None, None)


def set_flag(content, svg, country_name):
    """
    Replace the image of the flag next to the country name. Only src
    and alt change: the CSS class, and therefore the size, is kept.
    Return (content, replaced).
    """

    src = "data:image/svg+xml;base64," + base64.b64encode(
        svg.encode("utf-8")
    ).decode("ascii")

    def replace(match):

        rest = match.group(3)

        # Descriptive alternative text for screen readers.
        alt = html.escape(f"Flag of {country_name}", quote=True)

        rest, count = re.subn(r'\balt="[^"]*"', f'alt="{alt}"', rest, count=1)

        if not count:
            rest = f' alt="{alt}"' + rest

        return match.group(1) + src + match.group(2) + rest

    content, count = FLAG_IMG_RE.subn(replace, content, count=1)

    return content, bool(count)


# ============================================================
# STARS
# ============================================================

def full_stars(percent):
    """Number of full stars (0 - 5) for a percentage, see STAR_RULES."""

    for lower_bound, stars in STAR_RULES:

        if percent >= lower_bound:
            return stars

    return 0


def parse_percent(text):
    """Percentage as a float, or None when text is not a number."""

    if text is None:
        return None

    try:

        value = float(str(text).strip().rstrip("%").replace(",", "."))

    except ValueError:

        return None

    # Rejects nan and infinity
    if value != value or value in (float("inf"), float("-inf")):
        return None

    return value


def template_stars(content):
    """
    Return (full_star_svg, empty_star_svg) taken from the template,
    or None for the one that is not found.
    """

    full = empty = None

    for match in STAR_SVG_RE.finditer(content):

        if match.group(1) == "fas" and full is None:
            full = match.group()

        elif match.group(1) == "far" and empty is None:
            empty = match.group()

        if full and empty:
            break

    return full, empty


def set_not_available(content, name):
    """
    Show "Not available" instead of the stars of an indicator: the
    content of <span ... X_rating> (stars or text) and the hidden value
    next to it are replaced. Return (content, count).
    """

    rating = re.compile(
        r'(<span class="[^"]*\b' + name + r'_rating"[^>]*>)'
        r'(?:\s*<div\b.*?</div>|[^<]*)'
        r'(</span>)',
        re.DOTALL,
    )

    content, count = rating.subn(
        lambda match: match.group(1) + NOT_AVAILABLE_TEXT + match.group(2),
        content,
        count=1,
    )

    if count:

        content = re.sub(
            r'(<span class="[^"]*\b' + name + r'\b[^"]*\bd-none[^"]*">)[^<]*(</span>)',
            lambda match: match.group(1) + NOT_AVAILABLE_TEXT + match.group(2),
            content,
            count=1,
        )

    return content, count


def set_stars(content, cells):
    """
    Set the stars of the indicators in STAR_INDICATORS.

    For each indicator the star icons inside <span ... X_rating> are
    replaced with the full and empty stars that match its percentage,
    and the percentage in the tooltip and in the hidden value
    (<span class="h3 ... X d-none">) is updated. A value that is not
    available shows only empty stars and the text n/a.

    Return (content, shown) where shown maps the indicator class to
    (percentage text, full stars).
    """

    full_svg, empty_svg = template_stars(content)

    if not (full_svg and empty_svg):

        print(
            "WARNING: full or empty star icon not found in the template. "
            "Stars not changed."
        )

        return content, {}

    shown = {}

    for name, cell in STAR_INDICATORS.items():

        rating = re.compile(
            r'(<span class="[^"]*\b' + name + r'_rating"[^>]*>\s*<div [^>]*?'
            r'data-original-title=)[^\s>]+([^>]*>)'
            r'(?:\s*<svg class="svg-inline--fa fa-star .*?</svg>)+'
            r'(\s*</div>)',
            re.DOTALL,
        )

        text = cell_text(cells, cell)

        percent = parse_percent(text)

        if percent is None:

            # No value (e.g. NSi4.1 when the country has no discovery
            # service, so the cell of summary.xlsx is empty): no stars,
            # only the text "Not available", as in the template.
            content, count = set_not_available(content, name)

            if not count:
                print(f"WARNING: stars of {name} not found in {TEMPLATE_FILE}.")
                continue

            shown[name] = (NOT_AVAILABLE_TEXT, None)

            continue

        stars = full_stars(percent)

        label = f"{text.rstrip('%').strip()}%"

        star_icons = full_svg * stars + empty_svg * (TOTAL_STARS - stars)

        content, count = rating.subn(
            lambda match: (
                match.group(1) + html.escape(label, quote=True)
                + match.group(2) + star_icons + match.group(3)
            ),
            content,
            count=1,
        )

        if not count:

            # The template shows an indicator without data as plain text
            # (<span ... X_rating>Not available</span>, e.g. NSi4.4), with
            # no stars: build the same markup used by the other indicators.
            #
            # A <div> is not allowed inside a <p>: the browser moves it out
            # of the paragraph (and out of the "h5" span, so the stars get
            # smaller and lower). The template fixes this at load time with
            # a small script that puts back every element carrying
            # data-sf-nesting-track-id inside the element whose id is its
            # parent id ("a.b.c" goes into "a.b"). The same ids, and the
            # empty <p></p> that follows the other indicators, are added
            # here so that this indicator ends up with the same structure.
            track_id = f"dashboard_{name}"

            # Same line ending as the template (CRLF or LF).
            newline = "\r\n" if "\r\n" in content else "\n"

            plain = re.compile(
                r'(<p class=text-center)(>\s*'
                r'<span class="[^"]*\b' + name + r'\b[^"]*\bd-none[^"]*">[^<]*</span>\s*'
                r'<span class="[^"]*\b' + name + r'_rating")([^>]*>)[^<]*</span>'
                r'(\s*</p>)'
            )

            content, count = plain.subn(
                lambda match: (
                    match.group(1)
                    + f" data-sf-nesting-track-id={track_id}"
                    + match.group(2)
                    + f" data-sf-nesting-track-id={track_id}.2"
                    + match.group(3)
                    + '<div title data-toggle=tooltip data-placement=top '
                    + 'data-original-title=' + html.escape(label, quote=True)
                    + f" data-sf-nesting-track-id={track_id}.2.1>"
                    + star_icons + '</div></span></p>' + newline + ' <p></p>'
                ),
                content,
                count=1,
            )

        if not count:

            print(f"WARNING: stars of {name} not found in {TEMPLATE_FILE}.")

            continue

        # Hidden value next to the stars, e.g. <span class="h3 ... DSi_2_0 d-none ...">92%</span>
        content = re.sub(
            r'(<span class="[^"]*\b' + name + r'\b[^"]*\bd-none[^"]*">)[^<]*(</span>)',
            lambda match: match.group(1) + html.escape(label, quote=False) + match.group(2),
            content,
            count=1,
        )

        shown[name] = (label, stars)

    return content, shown


# ============================================================
# MAIN
# ============================================================

def main():

    if not TEMPLATE_FILE.exists():

        print(f"WARNING: template {TEMPLATE_FILE} not found. Dashboard not created.")

        return 1

    if not SUMMARY_FILE.exists():

        print(f"WARNING: {SUMMARY_FILE} not found. Dashboard not created.")

        return 1

    state = read_state()

    if state is None:

        print(
            f"WARNING: {STATE_FILE} not found or unreadable, the harvested "
            "country is unknown. Dashboard not created."
        )

        return 1

    country = str(state.get("country") or "").strip()

    if not country:

        print("WARNING: no country in the download state. Dashboard not created.")

        return 1

    if not state.get("completed"):

        print(
            f"WARNING: the metadata download of {country} is not complete, "
            "the figures are partial. Dashboard not created."
        )

        return 1

    # --------------------------------------------------------
    # Values
    # --------------------------------------------------------

    try:

        cells = read_cells(str(SUMMARY_FILE))

    except Exception as error:  # damaged or locked workbook

        print(f"WARNING: cannot read {SUMMARY_FILE}: {error}. Dashboard not created.")

        return 1

    counts = count_resource_types(INPUT_DIR)

    country_name, flag_key = country_info(country)

    if not country_name:

        print(
            f"WARNING: no full name for {country} in country_flags.py: "
            "the code is shown instead."
        )

        country_name = country

    values = {
        "#COUNTRY_NAME#": country_name,
        "#COUNTRY_ENDPOINT#": cell_text(cells, ENDPOINT_CELL) or state.get("service_url"),
        "#COUNTRY_DATE_HARVEST#": cell_text(cells, DATE_CELL),
        "#NUM_DATASET#": counts["dataset"],
        "#NUM_SERIES#": counts["series"],
        "#NUM_SERVICES#": counts["service"],
    }

    for placeholder, cell in DSI_CELLS.items():
        values[placeholder] = cell_text(cells, cell)

    # The workbook must belong to the same harvest as the metadata folder.
    summary_endpoint = cell_text(cells, ENDPOINT_CELL)

    if summary_endpoint and state.get("service_url") and summary_endpoint != state["service_url"]:

        print(
            f"WARNING: the endpoint in {SUMMARY_FILE} ({ENDPOINT_CELL}) differs "
            "from the one of the last harvest. Were the indicator scripts run?"
        )

    # --------------------------------------------------------
    # Fill the template
    # --------------------------------------------------------

    # Read and write bytes: line endings and encoding of the template
    # are kept as they are.
    content = TEMPLATE_FILE.read_bytes().decode("utf-8")

    missing_values = []

    for placeholder, value in values.items():

        if placeholder not in content:

            print(f"WARNING: {placeholder} not found in {TEMPLATE_FILE}.")

            continue

        if value is None or str(value) == "":

            missing_values.append(placeholder)

            value = NOT_AVAILABLE

        # Values are text inside HTML: escape &, < and >.
        content = content.replace(placeholder, html.escape(str(value), quote=False))

    content, stars_shown = set_stars(content, cells)

    previous, previous_code = read_previous_results(PREVIOUS_RESULTS_FILE, country)

    content, trends_shown = set_trends(content, cells, previous)

    content, excel_how = set_excel_link(content, country)

    if excel_how is None:

        print(
            f"WARNING: {EXCEL_PLACEHOLDER} (or the link of the Download button) "
            f"not found in {TEMPLATE_FILE}: Excel link not changed."
        )

    svg, flag_source = flag_svg(flag_key)

    if svg is None:

        print(f"WARNING: no flag for {country}: the flag of the template is kept.")

    else:

        content, replaced = set_flag(content, svg, country_name)

        if not replaced:

            print(f"WARNING: flag image not found in {TEMPLATE_FILE}.")

            flag_source = None

    leftovers = sorted(set(re.findall(r"#[A-Za-z_0-9]+#", content)) & set(values))

    if leftovers:

        print(f"WARNING: placeholders still present: {', '.join(leftovers)}")

    target = RESULTS_DIR / (UNSAFE_CHARACTERS.sub("_", country) + ".html")

    try:

        RESULTS_DIR.mkdir(parents=True, exist_ok=True)

        target.write_bytes(content.encode("utf-8"))

    except OSError as error:

        print(f"WARNING: cannot write {target}: {error}")

        return 1

    # --------------------------------------------------------
    # Report
    # --------------------------------------------------------

    print(f"Dashboard of {country} saved to: {target}")

    if excel_how:

        print(
            f"  {'Download link':<24} = {excel_file_name(country)}.xlsx "
            f"({excel_how})"
        )

    if svg is not None and flag_source:

        print(f"  {'flag':<24} = {flag_key} ({flag_source})")

    for placeholder, value in values.items():

        print(f"  {placeholder:<24} = {value if value not in (None, '') else NOT_AVAILABLE}")

    for name, (label, stars) in stars_shown.items():

        if stars is None:

            print(f"  {name:<24} = {label} (no stars, trend '-')")

            continue

        print(
            f"  {name:<24} = {label:<5} {stars} full / "
            f"{TOTAL_STARS - stars} empty stars"
        )

    # Comparison with the previous year.
    print()
    print(
        f"Comparison with the previous year ({PREVIOUS_RESULTS_FILE}"
        + (f", {previous_code}" if previous_code else ", no data")
        + "):"
    )
    print(f"  {'indicator':<10} {'new':>8} {'previous':>9} {'change':>10}  trend")

    symbols = {"up": "up", "down": "down", "equal": "=", None: NO_TREND}

    for name, (indicator, current_text, previous_text, change, direction) in trends_shown.items():

        unit = "%" if TREND_INDICATORS[name][2] == "count" else " pt"

        if change is None:
            change_text = ""
        elif change == float("inf"):
            change_text = "from 0"
        else:
            change_text = f"{change:+.1f}{unit}"

        print(
            f"  {indicator:<10} {current_text or NOT_AVAILABLE:>8} "
            f"{previous_text or NOT_AVAILABLE:>9} {change_text:>10}  {symbols[direction]}"
        )

    if missing_values:

        print(
            f"WARNING: no value for {', '.join(missing_values)}: "
            f"'{NOT_AVAILABLE}' written."
        )

    return 0


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    sys.exit(main())
