"""
Display the INSPIRE monitoring indicators stored in summary.xlsx.

The percentage indicators (DSi2.x, NSi2.x, NSi4.x, MDi...) are shown
in a table with a bar for each value. The count indicators DSi1.1 -
DSi1.5 are not percentages, so they are listed separately.

Only the Python standard library is used (no openpyxl), reading the
xlsx file as a ZIP archive. Both inline strings and shared strings
are supported, so the file can be saved by Excel.

Usage:
    python display_results.py [path/to/summary.xlsx]
"""

import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


# ============================================================
# CONFIGURATION
# ============================================================

SUMMARY_FILE = Path("summary.xlsx")

# Cells with the endpoint and the harvest date.
ENDPOINT_CELL = "B1"
HARVEST_DATE_CELL = "B2"

# Indicator codes (column A) that are counts, not percentages.
COUNT_INDICATORS = {
    "DSi1.1",
    "DSi1.2",
    "DSi1.3",
    "DSi1.4",
    "DSi1.5",
}

# Indicator codes (column A) that are never displayed.
HIDDEN_INDICATORS = {
    "MDi1.1",
    "MDi1.2",
}

# Rows after this one (additional information, statistics) are not
# indicators. The separator line "-----" in column A ends the scan.
SEPARATOR_PREFIX = "-----"

# A cell in column A is an indicator when it looks like DSi1.1,
# DSi2, NSi2.1, NSi4.4, MDi1.2 ...
INDICATOR_PATTERN = re.compile(r"^[A-Za-z]{2,3}i\d+(\.\d+)?$")

BAR_WIDTH = 40

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS = {"m": MAIN_NS}


# ============================================================
# XLSX READER (standard library only)
# ============================================================

def _read_shared_strings(archive):

    if "xl/sharedStrings.xml" not in archive.namelist():
        return []

    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))

    strings = []

    for item in root.findall("m:si", NS):

        # Plain <t> or rich text made of several <r><t> runs.
        text = "".join(
            node.text or "" for node in item.iter(f"{{{MAIN_NS}}}t")
        )

        strings.append(text)

    return strings


def read_cells(xlsx_path):
    """
    Return a dict {cell reference: value} for the first worksheet.
    Values are strings or numbers as stored in the file; empty
    cells are returned as an empty string.
    """

    with zipfile.ZipFile(xlsx_path) as archive:

        shared = _read_shared_strings(archive)

        root = ET.fromstring(
            archive.read("xl/worksheets/sheet1.xml")
        )

    cells = {}

    for cell in root.iter(f"{{{MAIN_NS}}}c"):

        ref = cell.attrib.get("r")
        cell_type = cell.attrib.get("t")

        if cell_type == "inlineStr":

            value = "".join(
                node.text or ""
                for node in cell.iter(f"{{{MAIN_NS}}}t")
            )

        else:

            node = cell.find("m:v", NS)
            value = node.text if node is not None and node.text else ""

            if cell_type == "s" and value != "":
                value = shared[int(value)]

        cells[ref] = value.strip()

    return cells


# ============================================================
# INDICATOR EXTRACTION
# ============================================================

def _to_number(text):

    try:
        return float(text.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def read_indicators(cells):
    """
    Walk column A from the top and return (sections, counts).

    sections: list of (section title, [(code, value), ...]) with the
              percentage indicators.
    counts  : list of (code, value) with the count indicators.

    A row in column A that is not an indicator code and has text is
    a section title. The scan stops at the separator line.
    """

    last_row = max(
        int(re.sub(r"\D", "", ref)) for ref in cells
    )

    sections = []
    counts = []

    current_title = None
    current_items = None

    for row in range(1, last_row + 1):

        label = cells.get(f"A{row}", "")

        if label.startswith(SEPARATOR_PREFIX):
            break

        if not label:
            continue

        if INDICATOR_PATTERN.match(label):

            if label in HIDDEN_INDICATORS:
                continue

            value = _to_number(cells.get(f"B{row}", ""))

            if label in COUNT_INDICATORS:
                counts.append((label, value))
                continue

            if current_items is None:
                current_title = "Indicators"
                current_items = []
                sections.append((current_title, current_items))

            current_items.append((label, value))

        else:

            # A text row that is not an indicator: new section.
            # The first rows (endpoint, harvest date, title) have no
            # indicators below them and are dropped when empty.
            current_title = label
            current_items = []
            sections.append((current_title, current_items))

    sections = [item for item in sections if item[1]]

    return sections, counts


# ============================================================
# DISPLAY
# ============================================================

def make_bar(value):

    if value is None:
        return " " * (BAR_WIDTH + 2)

    # Keep the bar inside its width even for out of range values
    clipped = max(0.0, min(100.0, value))

    filled = round(clipped / 100 * BAR_WIDTH)

    return "[" + "#" * filled + "-" * (BAR_WIDTH - filled) + "]"


def format_value(value):

    if value is None:
        return "   n/a"

    if value == int(value):
        return f"{int(value):>4} %"

    return f"{value:>6.1f} %"


def display(cells):

    sections, counts = read_indicators(cells)

    width = 20 + BAR_WIDTH + 12

    print("=" * width)
    print("INSPIRE MONITORING INDICATORS")
    print("=" * width)
    print(f"Endpoint     : {cells.get(ENDPOINT_CELL, '') or 'n/a'}")
    print(f"Harvest date : {cells.get(HARVEST_DATE_CELL, '') or 'n/a'}")

    # The counts come first, before the percentage sections.
    if counts:

        print()
        print("Number of metadata (not percentages)")
        print("-" * width)

        for code, value in counts:

            shown = "n/a" if value is None else f"{int(value)}"

            print(f"  {code:<10} {shown:>8}")

    for title, items in sections:

        print()
        print(title)
        print("-" * width)

        for code, value in items:

            print(
                f"  {code:<10} {make_bar(value)} {format_value(value)}"
            )

    print("=" * width)


# ============================================================
# MAIN
# ============================================================

def main():

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SUMMARY_FILE

    if not path.exists():

        print(f"File not found: {path}")

        return 1

    try:

        cells = read_cells(path)

    except (zipfile.BadZipFile, KeyError, ET.ParseError) as error:

        print(f"Cannot read {path}: {error}")

        return 1

    display(cells)

    return 0


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    sys.exit(main())

