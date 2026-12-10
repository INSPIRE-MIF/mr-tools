import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================
#
# DSi2.2 restricts DSi2 (conformity to Commission Regulation (EU)
# No 1089/2010) to the spatial data sets whose theme belongs to
# INSPIRE Annex II.
#
# The conformity check is identical to 6_calculate_DSi2_Jordi.py:
# a DQ_ConformanceResult whose specification title contains
# "1089/2010" AND whose own gmd:pass/gco:Boolean is true.
#
# The reported percentage is computed over the Annex II subset:
#   DSi2.2 = conformant Annex II data sets / Annex II data sets * 100

# Root folder where 0_download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi2.2 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI22_CELL = "B20"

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
# See 6_calculate_DSi2_Jordi.py for the explanation of the digit
# order "1089/2010".
REGULATION_1089_FRAGMENT = "1089/2010"


# ============================================================
# ANNEX II THEME DEFINITIONS
# ============================================================
#
# The four INSPIRE Annex II themes and their two-letter codes:
#   el Elevation
#   ge Geology
#   lc Land cover
#   oi Orthoimagery
#
# A record belongs to Annex II when it carries one of these
# themes. This mirrors the historical SQL filter, which detects
# the theme either by the INSPIRE theme reference (http://.../
# inspire.ec.europa.eu/.../theme/<code>, the "theme_xx" markers)
# or by the translated theme name combined with the GEMET INSPIRE
# themes thesaurus.

# INSPIRE theme URI codes (language-independent) for Annex II.
ANNEX_II_THEME_CODES = {
    "el", "ge", "lc", "oi",
}

# Translated theme names (lower-case) taken from the historical
# query, grouped per Annex II theme. Matching any of these keyword
# values together with the GEMET INSPIRE themes thesaurus marks
# the record as Annex II.
ANNEX_II_THEME_NAMES = {
    # el - Elevation
    "релеф", "elevacions", "visine", "nadmořská výška", "højde",
    "hoogte", "elevation", "kõrgused", "korkeus", "altitude",
    "höhe", "υψομετρία", "domborzat", "hæð", "elevazione",
    "augstums", "aukštis", "elevazzjoni", "høyde",
    "ukształtowanie terenu", "elevație", "výška",
    "digitalni model višin", "elevaciones", "höjd",
    # ge - Geology
    "геология", "geologia", "geologija", "geologie", "geologi",
    "geology", "geoloogia", "géologie", "γεωλογία", "földtan",
    "jarðfræði", "ģeoloģija", "ġeologija", "geológia", "geología",
    # lc - Land cover
    "земна покривка", "coberta terrestre", "pokrov zemljišta",
    "krajinný pokryv", "arealdække", "bodemgebruik", "land cover",
    "maakate", "maanpeite", "occupation des terres",
    "bodenbedeckung", "κάλυψη γης", "a felszín borítása",
    "landgerð", "copertura del suolo", "zemes virsma",
    "žemės danga", "kopertura ta' l-art", "arealdekke",
    "użytkowanie terenu", "ocupação do solo", "acoperire terestră",
    "krajinná pokrývka (land cover)", "pokrovnost tal",
    "cubierta terrestre", "landtäcke",
    # oi - Orthoimagery
    "ортоизображение", "ortoimatges", "ortofotosnimke",
    "ortofotosnímky", "ortofoto", "orthobeeldvorming",
    "orthoimagery", "ortokujutised", "ortoilmakuvat",
    "ortho-imagerie", "orthofotografie", "ορθοφωτογραφία",
    "ortofotók", "uppréttar fjarkönnunarmyndir", "orto immagini",
    "ortofotogrāfija", "ortofotografinis vaizdavimas",
    "sporządzanie ortoobrazów", "ortoimagens", "ortoimagini",
    "ortometria", "ortoimágenes",
}

# Fragment of the GEMET INSPIRE themes thesaurus title.
GEMET_INSPIRE_THEMES = "gemet - inspire themes"


# ============================================================
# HELPERS
# ============================================================

def _normalise(text):

    # Lower-case and collapse whitespace for robust comparison.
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
# ANNEX II DETECTION
# ============================================================

def _theme_anchor_is_annex_ii(keywords):

    # INSPIRE theme reference such as
    # http://inspire.ec.europa.eu/theme/el
    # carried by an anchor href.
    for keyword in keywords.findall("gmd:keyword", NS):

        for anchor in keyword.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
            href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
            low = href.lower()
            if "inspire.ec.europa.eu" in low and "/theme/" in low:
                code = low.rsplit("/theme/", 1)[1].strip("/").split("/")[0]
                if code in ANNEX_II_THEME_CODES:
                    return True

    return False


def _thesaurus_is_gemet_inspire(keywords):

    title = keywords.find(
        "gmd:thesaurusName/gmd:CI_Citation/gmd:title",
        NS
    )

    if title is None:
        return False

    title_text = _normalise("".join(title.itertext()))

    return GEMET_INSPIRE_THEMES in title_text


def _theme_name_is_annex_ii(keywords):

    # Translated theme name as keyword value, combined with the
    # GEMET INSPIRE themes thesaurus.
    if not _thesaurus_is_gemet_inspire(keywords):
        return False

    for keyword in keywords.findall("gmd:keyword", NS):
        value = _normalise("".join(keyword.itertext()))
        if value in ANNEX_II_THEME_NAMES:
            return True

    return False


def is_annex_ii(root):

    # A record is Annex II if any MD_Keywords block carries an
    # Annex II theme, detected by INSPIRE theme reference or by a
    # translated theme name with the GEMET INSPIRE themes thesaurus.
    for keywords in root.iter(f"{{{GMD_NAMESPACE}}}MD_Keywords"):

        if _theme_anchor_is_annex_ii(keywords):
            return True

        if _theme_name_is_annex_ii(keywords):
            return True

    return False


# ============================================================
# CONFORMITY CHECK (same logic as 6_calculate_DSi2_Jordi.py)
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


def _title_matches_1089(conformance_result):

    title = conformance_result.find(
        "gmd:specification/gmd:CI_Citation/gmd:title",
        NS
    )

    if title is None:
        return False

    title_text = "".join(title.itertext())
    if REGULATION_1089_FRAGMENT in title_text:
        return True

    for anchor in title.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
        href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
        if REGULATION_1089_FRAGMENT in href:
            return True

    return False


def is_conformant(root):

    for conformance_result in root.iter(
        f"{{{GMD_NAMESPACE}}}DQ_ConformanceResult"
    ):
        if (
            _title_matches_1089(conformance_result)
            and _conformance_result_pass_true(conformance_result)
        ):
            return True

    return False


# ============================================================
# PER-FILE CLASSIFICATION
# ============================================================

def classify(xml_file):
    """
    Return a tuple (is_annex_ii_dataset, is_conformant).

    is_annex_ii_dataset : the record is a dataset/series whose
                          theme belongs to INSPIRE Annex II.
    is_conformant       : that record is also conformant to the
                          Commission Regulation (EU) No 1089/2010.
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

    if not is_annex_ii(root):
        return False, False

    return True, is_conformant(root)


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    xml_files = sorted(input_dir.rglob("*.xml"))

    annex_ii_total = 0
    conformant_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        is_annex_ii_dataset, is_conformant = classify(xml_file)

        if is_annex_ii_dataset:
            annex_ii_total += 1

            if is_conformant:
                conformant_total += 1

    return annex_ii_total, conformant_total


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

    annex_ii_total, conformant_total = scan_metadata(
        INPUT_DIR
    )

    # Percentage of conformant Annex II data sets, rounded to the
    # nearest integer. If there are no Annex II data sets, it is 0.
    if annex_ii_total > 0:
        percentage = round(
            conformant_total / annex_ii_total * 100
        )
    else:
        percentage = 0

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSi2.2 - CONFORMITY OF ANNEX II SPATIAL DATA SETS")
    print("Commission Regulation (EU) No 1089/2010")
    print("=" * 60)
    print(f"Annex II spatial data sets         : {annex_ii_total}")
    print(f"Conformant Annex II data sets      : {conformant_total}")
    print("-" * 60)
    print(f"DSi2.2 (conformant %)              : {percentage}")
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI22_CELL: percentage},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI22_CELL} = {percentage}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi2.2 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

