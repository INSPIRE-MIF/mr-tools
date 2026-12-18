import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================
#
# NSi4 - conformity of network services to Commission Regulation
# (EC) No 976/2009.
#
# Numerator  : network service records (hierarchyLevel = service)
#              that reference Commission Regulation (EC) No
#              976/2009 in a conformance result whose own
#              gmd:pass/gco:Boolean is true.
# Denominator: all network service records.
#
#   NSi4 = conformant network services / network services * 100
#
# The conformity check mirrors 6_calculate_DSi2_Jordi.py: title and
# pass must belong to the SAME DQ_ConformanceResult.

# Root folder where 0_download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the NSi4 value.
SUMMARY_FILE = Path("summary.xlsx")
NSI4_CELL = "B29"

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

# INSPIRE resource type for a network service.
SERVICE_SCOPE_CODE = "service"

# Reference to Commission Regulation (EC) No 976/2009.
# The regulation title reads "... No 976/2009", so the textual
# fragment is "976/2009", while the ELI anchor href carries
# "eli/reg/2009/976". Either one marks the reference.
REGULATION_976_FRAGMENTS = (
    "976/2009",
    "eli/reg/2009/976",
)


# ============================================================
# HELPERS
# ============================================================

def get_scope_code(root):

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
# Mirrors the historical approach used for DSi2: the title match
# and the pass value must belong to the SAME DQ_ConformanceResult.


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


def _title_matches_976(conformance_result):

    # gmd:specification/gmd:CI_Citation/gmd:title/* , matching a
    # CharacterString text or an Anchor (text or href) that
    # references Commission Regulation (EC) No 976/2009.
    title = conformance_result.find(
        "gmd:specification/gmd:CI_Citation/gmd:title",
        NS
    )

    if title is None:
        return False

    title_text = "".join(title.itertext())
    for fragment in REGULATION_976_FRAGMENTS:
        if fragment in title_text:
            return True

    for anchor in title.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
        href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
        for fragment in REGULATION_976_FRAGMENTS:
            if fragment in href:
                return True

    return False


def is_conformant(root):

    for conformance_result in root.iter(
        f"{{{GMD_NAMESPACE}}}DQ_ConformanceResult"
    ):
        if (
            _title_matches_976(conformance_result)
            and _conformance_result_pass_true(conformance_result)
        ):
            return True

    return False


# ============================================================
# PER-FILE CLASSIFICATION
# ============================================================

def classify(xml_file):
    """
    Return a tuple (is_service, is_conformant).

    is_service   : the record is a network service.
    is_conformant: that service references Commission Regulation
                   (EC) No 976/2009 and declares a positive
                   conformance result on the same DQ_ConformanceResult.
    """

    try:
        tree = ET.parse(xml_file)
    except ET.ParseError as error:
        print(f"  WARNING: cannot parse {xml_file.name}: {error}")
        return False, False

    root = tree.getroot()

    scope = get_scope_code(root)

    if scope != SERVICE_SCOPE_CODE:
        return False, False

    return True, is_conformant(root)


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    xml_files = sorted(input_dir.rglob("*.xml"))

    service_total = 0
    conformant_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        is_service, is_conformant = classify(xml_file)

        if is_service:
            service_total += 1

            if is_conformant:
                conformant_total += 1

    return service_total, conformant_total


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

    service_total, conformant_total = scan_metadata(
        INPUT_DIR
    )

    # Percentage of conformant network services, rounded to the
    # nearest integer. If there are no services, the indicator is not
    # available: the cell of summary.xlsx is left empty (not 0%).
    if service_total > 0:
        percentage = round(
            conformant_total / service_total * 100
        )
    else:
        percentage = ""

    shown = percentage if percentage != "" else "not available (no network service)"

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("NSi4 - CONFORMITY OF NETWORK SERVICES (INSPIRE)")
    print("Commission Regulation (EC) No 976/2009")
    print("=" * 60)
    print(f"Network services                   : {service_total}")
    print(f"Conformant network services        : {conformant_total}")
    print("-" * 60)
    print(f"NSi4 (conformant %)                : {shown}")
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {NSI4_CELL: percentage},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {NSI4_CELL} = {percentage if percentage != '' else '(empty)'}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "NSi4 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

