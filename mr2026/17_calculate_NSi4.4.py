import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================
#
# NSi4.4 - conformity of transformation services to Commission
# Regulation (EC) No 976/2009.
#
# Numerator  : transformation service records (hierarchyLevel =
#              service and service type = transformation) that
#              reference the Commission Regulation (EC) No 976/2009
#              in a conformance result whose own gmd:pass/gco:Boolean
#              is true.
# Denominator: all transformation service records.
#
#   NSi4.4 = conformant transformation services
#            / transformation services * 100
#
# The conformity check mirrors 13_calculate_NSi4.py: title and pass
# must belong to the SAME DQ_ConformanceResult.

# Root folder where 0_download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the NSi4.4 value.
SUMMARY_FILE = Path("summary.xlsx")
NSI44_CELL = "B33"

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

# INSPIRE SpatialDataServiceType code list (code space of the
# LocalName element that carries the service type value).
SPATIAL_DATA_SERVICE_TYPE_CODELIST = (
    "inspire.ec.europa.eu/metadata-codelist/spatialdataservicetype"
)

# Service type that identifies a transformation service.
TRANSFORMATION_SERVICE_TYPE = "transformation"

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

def _normalise(text):

    return " ".join(text.split()).lower()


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
# TRANSFORMATION SERVICE TYPE
# ============================================================

def is_transformation_service(root):
    """
    Return True if the service type of the record is
    "transformation".

    The type is expressed as a LocalName element whose codeSpace is
    the INSPIRE SpatialDataServiceType code list and whose text is
    the service type, e.g.:

        <ns2:LocalName
            codeSpace="http://inspire.ec.europa.eu/
                       metadata-codelist/SpatialDataServiceType">
            transformation
        </ns2:LocalName>

    As a fallback the value is also accepted when it appears inside
    a serviceType element (srv:SV_ServiceIdentification/serviceType)
    regardless of its code space. Namespaces are matched by local
    name because the prefix varies between records.
    """

    for element in root.iter():

        tag = element.tag
        if not isinstance(tag, str):
            continue

        local = tag.rsplit("}", 1)[-1]

        if local == "LocalName":
            code_space = _normalise(element.attrib.get("codeSpace", ""))
            if SPATIAL_DATA_SERVICE_TYPE_CODELIST in code_space:
                if _normalise(element.text or "") == TRANSFORMATION_SERVICE_TYPE:
                    return True

        elif local == "serviceType":
            # serviceType may wrap a LocalName (handled above) or
            # carry the value as its own text.
            text = _normalise("".join(element.itertext()))
            if text == TRANSFORMATION_SERVICE_TYPE:
                return True

    return False


# ============================================================
# CONFORMITY CHECK (same logic as 13_calculate_NSi4.py)
# ============================================================

def _boolean_is_true(boolean):

    return (
        boolean is not None
        and boolean.text is not None
        and boolean.text.strip().lower() in ("true", "1")
    )


def _conformance_result_pass_true(conformance_result):

    for pass_element in conformance_result.findall("gmd:pass", NS):

        for tag in ("Boolean", "boolean"):
            boolean = pass_element.find(f"gco:{tag}", NS)
            if _boolean_is_true(boolean):
                return True

    return False


def _title_matches_976(conformance_result):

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
    Return a tuple (is_transformation, is_conformant).

    is_transformation : the record is a transformation service.
    is_conformant     : that transformation service references
                        Commission Regulation (EC) No 976/2009 and
                        declares a positive conformance result on
                        the same DQ_ConformanceResult.
    """

    try:
        tree = ET.parse(xml_file)
    except ET.ParseError as error:
        print(f"  WARNING: cannot parse {xml_file.name}: {error}")
        return False, False

    root = tree.getroot()

    if get_scope_code(root) != SERVICE_SCOPE_CODE:
        return False, False

    if not is_transformation_service(root):
        return False, False

    return True, is_conformant(root)


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    xml_files = sorted(input_dir.rglob("*.xml"))

    transformation_total = 0
    conformant_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        is_transformation, is_conformant = classify(xml_file)

        if is_transformation:
            transformation_total += 1

            if is_conformant:
                conformant_total += 1

    return transformation_total, conformant_total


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

    transformation_total, conformant_total = scan_metadata(
        INPUT_DIR
    )

    # Percentage of conformant transformation services, rounded to
    # the nearest integer. If there are none, the indicator is not
    # available: the cell of summary.xlsx is left empty (not 0%).
    if transformation_total > 0:
        percentage = round(
            conformant_total / transformation_total * 100
        )
    else:
        percentage = ""

    shown = percentage if percentage != "" else "not available (no transformation service)"

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("NSi4.4 - CONFORMITY OF TRANSFORMATION SERVICES (INSPIRE)")
    print("Commission Regulation (EC) No 976/2009")
    print("=" * 60)
    print(f"Transformation services            : {transformation_total}")
    print(f"Conformant transformation services : {conformant_total}")
    print("-" * 60)
    print(f"NSi4.4 (conformant %)              : {shown}")
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {NSI44_CELL: percentage},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {NSI44_CELL} = {percentage if percentage != '' else '(empty)'}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "NSi4.4 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

