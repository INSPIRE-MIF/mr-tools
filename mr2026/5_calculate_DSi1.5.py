import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================

# Root folder where download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi1.5 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI15_CELL = "B11"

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

# INSPIRE Spatial scope code list. For DSi1.5 we count the
# records whose spatial scope is "National".
SPATIAL_SCOPE_NATIONAL_URI = (
    "http://inspire.ec.europa.eu/metadata-codelist/SpatialScope/national"
)

# Exact keyword value that identifies the National spatial scope.
NATIONAL_KEYWORD_STRING = "national"

# Exact thesaurus title string of the Spatial scope code list.
SPATIAL_SCOPE_THESAURUS_STRING = "spatial scope"


# ============================================================
# NATIONAL SPATIAL SCOPE MATCHING
# ============================================================
#
# According to the INSPIRE monitoring specification, a record has
# the National spatial scope if it carries a keyword expressed as
# either (one, the other, or both):
#
#   1) an anchor:
#      <gmx:Anchor
#          xlink:href="http://inspire.ec.europa.eu/
#                      metadata-codelist/SpatialScope/national">
#          National</gmx:Anchor>
#
#   2) character strings: the keyword value
#      <gco:CharacterString>National</gco:CharacterString>
#      combined with the Spatial scope thesaurus
#      <gco:CharacterString>Spatial scope</gco:CharacterString>
#
# These markers appear inside a gmd:MD_Keywords block.


def _normalise(text):

    # Lower-case and collapse all whitespace so that the keyword
    # comparison is robust to spacing/case differences.
    return " ".join(text.split()).lower()


def _keywords_values(keywords):

    # Collect the text of the keyword values of a MD_Keywords
    # block (gmd:keyword/gco:CharacterString and gmx:Anchor).
    values = []

    for keyword in keywords.findall("gmd:keyword", NS):
        text = "".join(keyword.itertext()).strip()
        if text:
            values.append(_normalise(text))

    return values


def _thesaurus_is_spatial_scope(keywords):

    # Check the thesaurus title for the "Spatial scope" string,
    # either as CharacterString or as an Anchor text/href.
    thesaurus = keywords.find(
        "gmd:thesaurusName/gmd:CI_Citation/gmd:title",
        NS
    )

    if thesaurus is None:
        return False

    title_text = "".join(thesaurus.itertext()).strip()

    if title_text and _normalise(title_text) == SPATIAL_SCOPE_THESAURUS_STRING:
        return True

    return False


def keywords_are_national(keywords):

    # keywords: a gmd:MD_Keywords element.

    # Criterion 1: anchor href pointing to the National spatial
    # scope code list entry, anywhere inside this keywords block.
    for anchor in keywords.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
        href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
        if SPATIAL_SCOPE_NATIONAL_URI in href:
            return True

    # Criterion 2: the keyword value "National" combined with the
    # "Spatial scope" thesaurus.
    values = _keywords_values(keywords)

    if NATIONAL_KEYWORD_STRING in values and _thesaurus_is_spatial_scope(
        keywords
    ):
        return True

    return False


# ============================================================
# CHECK NATIONAL SPATIAL SCOPE
# ============================================================

def is_national(xml_file):

    try:
        tree = ET.parse(xml_file)
    except ET.ParseError as error:
        print(f"  WARNING: cannot parse {xml_file.name}: {error}")
        return False

    root = tree.getroot()

    # A record has National spatial scope if any of its MD_Keywords
    # blocks carries the National marker (anchor or string + thesaurus).
    for keywords in root.iter(f"{{{GMD_NAMESPACE}}}MD_Keywords"):
        if keywords_are_national(keywords):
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
    national_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        total_files += 1

        if is_national(xml_file):
            national_total += 1

    return total_files, national_total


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

    total_files, national_total = scan_metadata(
        INPUT_DIR
    )

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSI 1.5 - NATIONAL SPATIAL SCOPE COUNT (INSPIRE)")
    print("=" * 60)
    print(f"Metadata files scanned        : {total_files}")
    print("-" * 60)
    print(
        f"NATIONAL SPATIAL SCOPE        : {national_total}"
    )
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI15_CELL: national_total},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI15_CELL} = {national_total}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi1.5 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

