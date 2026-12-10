import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================
#
# This is the "Jordi" variant of 6_calculate_DSi2.py. It uses a
# LESS RESTRICTIVE conformity rule: a record is considered to
# reference Commission Regulation (EU) No 1089/2010 when the
# fragment "2010/1089" appears in either an anchor href or a
# character string, anywhere in the record. The gco:Boolean of
# the self declaration must still be true.

# Root folder where 0_download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi2 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI2_CELL = "B18"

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

# INSPIRE resource types that are considered a spatial data set
# (same set used for DSi1.1): single dataset and dataset series.
DATASET_SCOPE_CODES = {
    "dataset",
    "series",
}

# Marker of the Commission Regulation (EU) No 1089/2010 reference.
# This mirrors the historical SQL query, which looks for the text
# "1089/2010" inside the conformance result specification title
# (contains(text(), "1089/2010")). Note the digit order: the
# regulation title reads "... No 1089/2010", so the fragment is
# "1089/2010" and NOT "2010/1089" (that latter form only appears
# in the ELI anchor href, which is why matching only on it missed
# most records).
REGULATION_1089_FRAGMENT = "1089/2010"


# ============================================================
# HELPERS
# ============================================================

def get_scope_code(root):

    # INSPIRE resource type from
    # gmd:hierarchyLevel/gmd:MD_ScopeCode/@codeListValue
    scope_code = root.find(
        ".//gmd:hierarchyLevel/gmd:MD_ScopeCode",
        NS
    )

    if scope_code is None:
        return None

    value = scope_code.attrib.get("codeListValue")

    if value:
        return value.strip()

    return None


# ============================================================
# CONFORMITY CHECK
# ============================================================
#
# This mirrors the historical SQL query. The two conditions are
# NOT checked independently over the whole document: they must
# belong to the SAME DQ_ConformanceResult.
#
# Query logic:
#   .../gmd:DQ_ConformanceResult
#         /gmd:specification/gmd:CI_Citation
#         /gmd:title/*[contains(text(), "1089/2010")]
#   then, from that same conformance result:
#         /gmd:pass/gco:Boolean = true
#
# The title child "*" matches either a gco:CharacterString or a
# gmx:Anchor, so we look at all descendant text and the anchor
# href of the title.


def _boolean_is_true(boolean):

    return (
        boolean is not None
        and boolean.text is not None
        and boolean.text.strip().lower() in ("true", "1")
    )


def _conformance_result_pass_true(conformance_result):

    # Read gmd:pass/gco:Boolean of THIS conformance result.
    # ISO 19139 uses gco:Boolean; some records use the lower-case
    # gco:boolean variant, so accept both.
    for pass_element in conformance_result.findall("gmd:pass", NS):

        for tag in ("Boolean", "boolean"):
            boolean = pass_element.find(f"gco:{tag}", NS)
            if _boolean_is_true(boolean):
                return True

    return False


def _title_matches_1089(conformance_result):

    # gmd:specification/gmd:CI_Citation/gmd:title/* , matching a
    # CharacterString text or an Anchor (text or href) that
    # contains the "1089/2010" fragment.
    title = conformance_result.find(
        "gmd:specification/gmd:CI_Citation/gmd:title",
        NS
    )

    if title is None:
        return False

    # Any descendant text of the title (covers CharacterString and
    # the visible text of an Anchor).
    title_text = "".join(title.itertext())
    if REGULATION_1089_FRAGMENT in title_text:
        return True

    # The query's "*" child also covers a gmx:Anchor whose value
    # may be carried by its xlink:href attribute.
    for anchor in title.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
        href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
        if REGULATION_1089_FRAGMENT in href:
            return True

    return False


def is_conformant_dataset(xml_file):
    """
    Return a tuple (is_dataset, is_conformant).

    is_dataset   : the record is a dataset or series.
    is_conformant: the record is a dataset/series that has a
                   DQ_ConformanceResult whose specification title
                   contains "1089/2010" AND whose own gmd:pass is
                   true (both conditions on the SAME conformance
                   result, as in the historical SQL query).
    """

    try:
        tree = ET.parse(xml_file)
    except ET.ParseError as error:
        print(f"  WARNING: cannot parse {xml_file.name}: {error}")
        return False, False

    root = tree.getroot()

    scope = get_scope_code(root)

    if scope not in DATASET_SCOPE_CODES:
        return False, False

    conformant = False

    for conformance_result in root.iter(
        f"{{{GMD_NAMESPACE}}}DQ_ConformanceResult"
    ):
        if (
            _title_matches_1089(conformance_result)
            and _conformance_result_pass_true(conformance_result)
        ):
            conformant = True
            break

    return True, conformant


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    xml_files = sorted(input_dir.rglob("*.xml"))

    dataset_total = 0
    conformant_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        is_dataset, is_conformant = is_conformant_dataset(xml_file)

        if is_dataset:
            dataset_total += 1

            if is_conformant:
                conformant_total += 1

    return dataset_total, conformant_total


# ============================================================
# MAIN
# ============================================================

def main():

    if not INPUT_DIR.exists():
        print(
            f"Input directory not found: {INPUT_DIR}"
        )
        print(
            "Run 0_download_csw_iso19139.py first."
        )
        return

    print(f"Scanning metadata in: {INPUT_DIR}")
    print()

    dataset_total, conformant_total = scan_metadata(
        INPUT_DIR
    )

    # Percentage of conformant data sets, rounded to the nearest
    # integer. If there are no data sets, the percentage is 0.
    if dataset_total > 0:
        percentage = round(
            conformant_total / dataset_total * 100
        )
    else:
        percentage = 0

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSi2 (Jordi) - CONFORMITY OF SPATIAL DATA SETS (INSPIRE)")
    print("Commission Regulation (EU) No 1089/2010")
    print("(title contains '1089/2010' AND same-result pass = true)")
    print("=" * 60)
    print(f"Spatial data sets (dataset+series) : {dataset_total}")
    print(f"Conformant data sets               : {conformant_total}")
    print("-" * 60)
    print(f"DSi2 (conformant %)                : {percentage}")
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI2_CELL: percentage},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI2_CELL} = {percentage}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi2 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

