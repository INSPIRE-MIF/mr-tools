import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================

# Root folder where download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi1.1 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI11_CELL = "B7"

GMD_NAMESPACE = "http://www.isotc211.org/2005/gmd"

NS = {
    "gmd": GMD_NAMESPACE,
}

# INSPIRE resource types that are considered "data set".
# In the INSPIRE context a data set covers both a single
# dataset and a dataset series.
DATASET_SCOPE_CODES = {
    "dataset",
    "series",
}


# ============================================================
# EXTRACT SCOPE CODE (RESOURCE TYPE)
# ============================================================

def get_scope_code(xml_file):

    # ISO 19139:
    #
    # <gmd:hierarchyLevel>
    #     <gmd:MD_ScopeCode
    #         codeListValue="dataset" ... />
    # </gmd:hierarchyLevel>
    #
    # The INSPIRE resource type is read from the
    # codeListValue attribute of gmd:MD_ScopeCode.

    try:
        tree = ET.parse(xml_file)
    except ET.ParseError as error:
        print(f"  WARNING: cannot parse {xml_file.name}: {error}")
        return None

    root = tree.getroot()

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
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    # Recursively collect every .xml file in the input
    # directory and all of its subfolders.
    xml_files = sorted(input_dir.rglob("*.xml"))

    counts = {
        "dataset": 0,
        "series": 0,
        "service": 0,
        "other": 0,
        "missing": 0,
    }

    total_files = 0
    dataset_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        total_files += 1

        scope = get_scope_code(xml_file)

        if scope is None:
            counts["missing"] += 1
        elif scope in counts:
            counts[scope] += 1
        else:
            counts["other"] += 1

        if scope in DATASET_SCOPE_CODES:
            dataset_total += 1

    return total_files, dataset_total, counts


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

    total_files, dataset_total, counts = scan_metadata(
        INPUT_DIR
    )

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSI 1.1 - DATA SET COUNT (INSPIRE)")
    print("=" * 60)
    print(f"Metadata files scanned        : {total_files}")
    print("-" * 60)
    print(f"  dataset                     : {counts['dataset']}")
    print(f"  series                      : {counts['series']}")
    print(f"  service                     : {counts['service']}")
    print(f"  other resource types        : {counts['other']}")
    print(f"  missing/invalid scope code  : {counts['missing']}")
    print("-" * 60)
    print(
        f"DATA SETS (dataset + series)  : {dataset_total}"
    )
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI11_CELL: dataset_total},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI11_CELL} = {dataset_total}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi1.1 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

