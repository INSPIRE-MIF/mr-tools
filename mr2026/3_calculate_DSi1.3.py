import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================

# Root folder where download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi1.3 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI13_CELL = "B9"

GMD_NAMESPACE = "http://www.isotc211.org/2005/gmd"
GCO_NAMESPACE = "http://www.isotc211.org/2005/gco"
GMX_NAMESPACE = "http://www.isotc211.org/2005/gmx"
XLINK_NAMESPACE = "http://www.w3.org/1999/xlink"

NS = {
    "gmd": GMD_NAMESPACE,
    "gco": GCO_NAMESPACE,
    "gmx": GMX_NAMESPACE,
    "xlink": XLINK_NAMESPACE,
}

# INSPIRE Priority data set code list. A record is counted as a
# Priority Data Set when one of its gmd:MD_Keywords blocks points
# to this thesaurus, either via the thesaurus title or via the
# anchor reference (xlink:href) that identifies a Priority data set.
PRIORITY_CODELIST_URI = (
    "http://inspire.ec.europa.eu/metadata-codelist/PriorityDataset"
)

# Exact keyword string that identifies a Priority data set.
# Matched case-insensitively with normalised whitespace.
PRIORITY_KEYWORD_STRING = "inspire priority data set"


# ============================================================
# PRIORITY DATA SET MATCHING
# ============================================================
#
# According to the INSPIRE monitoring specification, a record is
# a Priority Data Set if it carries a keyword expressed as either
# (one, the other, or both):
#
#   1) an anchor:
#      <gmx:Anchor
#          xlink:href="http://inspire.ec.europa.eu/
#                      metadata-codelist/PriorityDataset">...</>
#
#   2) a character string:
#      <gco:CharacterString>INSPIRE priority data set</>
#
# These markers appear as keyword values inside gmd:MD_Keywords.


def _normalise(text):

    # Lower-case and collapse all whitespace so that the keyword
    # comparison is robust to spacing/case differences.
    return " ".join(text.split()).lower()


def keywords_are_priority(keywords):

    # keywords: a gmd:MD_Keywords element.

    # Criterion 1: anchor href pointing to the Priority data set
    # code list, anywhere inside this keywords block.
    for anchor in keywords.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
        href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
        if PRIORITY_CODELIST_URI in href:
            return True

    # Criterion 2: the exact "INSPIRE priority data set" string,
    # anywhere inside this keywords block (CharacterString).
    for char_string in keywords.iter(
        f"{{{GCO_NAMESPACE}}}CharacterString"
    ):
        if char_string.text and _normalise(
            char_string.text
        ) == PRIORITY_KEYWORD_STRING:
            return True

    return False


# ============================================================
# CHECK PRIORITY DATA SET
# ============================================================

def is_priority_dataset(xml_file):

    try:
        tree = ET.parse(xml_file)
    except ET.ParseError as error:
        print(f"  WARNING: cannot parse {xml_file.name}: {error}")
        return False

    root = tree.getroot()

    # A record is a Priority Data Set if any of its MD_Keywords
    # blocks carries the Priority data set marker (anchor or
    # character string).
    for keywords in root.iter(f"{{{GMD_NAMESPACE}}}MD_Keywords"):
        if keywords_are_priority(keywords):
            return True

    return False


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    # Recursively collect every .xml file in the input
    # directory and all of its subfolders.
    xml_files = sorted(input_dir.rglob("*.xml"))

    total_files = 0
    priority_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        total_files += 1

        if is_priority_dataset(xml_file):
            priority_total += 1

    return total_files, priority_total


# ============================================================
# MAIN
# ============================================================

def main():

    if not INPUT_DIR.exists():
        print(
            f"Input directory not found: {INPUT_DIR}"
        )
        print(
            "Run download_csw_iso19139.py first."
        )
        return

    print(f"Scanning metadata in: {INPUT_DIR}")
    print()

    total_files, priority_total = scan_metadata(
        INPUT_DIR
    )

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSI 1.3 - PRIORITY DATA SET COUNT (INSPIRE)")
    print("=" * 60)
    print(f"Metadata files scanned        : {total_files}")
    print("-" * 60)
    print(
        f"PRIORITY DATA SETS            : {priority_total}"
    )
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI13_CELL: priority_total},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI13_CELL} = {priority_total}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi1.3 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

