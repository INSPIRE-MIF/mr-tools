import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================
#
# DSi2.1 restricts DSi2 (conformity to Commission Regulation (EU)
# No 1089/2010) to the spatial data sets whose theme belongs to
# INSPIRE Annex I.
#
# The conformity check is identical to 6_calculate_DSi2_Jordi.py:
# a DQ_ConformanceResult whose specification title contains
# "1089/2010" AND whose own gmd:pass/gco:Boolean is true.
#
# The reported percentage is computed over the Annex I subset:
#   DSi2.1 = conformant Annex I data sets / Annex I data sets * 100

# Root folder where 0_download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi2.1 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI21_CELL = "B19"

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
# ANNEX I THEME DEFINITIONS
# ============================================================
#
# The nine INSPIRE Annex I themes and their two-letter codes:
#   ad Addresses
#   au Administrative units
#   cp Cadastral parcels
#   rs Coordinate reference systems
#   gg Geographical grid systems
#   gn Geographical names
#   hy Hydrography
#   ps Protected sites
#   tn Transport networks
#
# A record belongs to Annex I when it carries one of these themes.
# This mirrors the historical SQL filter, which detects the theme
# either by the INSPIRE theme reference (http://.../inspire.ec.
# europa.eu/.../theme/<code>, the "theme_xx" markers) or by the
# translated theme name combined with the GEMET INSPIRE themes
# thesaurus.

# INSPIRE theme URI codes (language-independent) for Annex I.
ANNEX_I_THEME_CODES = {
    "ad", "au", "cp", "rs", "gg", "gn", "hy", "ps", "tn",
}

# Translated theme names (lower-case) taken from the historical
# query, grouped per Annex I theme. Matching any of these keyword
# values together with the GEMET INSPIRE themes thesaurus marks
# the record as Annex I.
ANNEX_I_THEME_NAMES = {
    # ad - Addresses
    "адреси", "adreces", "adrese", "adresy", "adresser", "adressen",
    "addresses", "aadressid", "osoitteet", "adresses", "adressen",
    "διευθύνσεις", "címek", "staðföng", "indirizzi", "adreses",
    "adresai", "endereços", "naslovi", "direcciones",
    # au - Administrative units
    "административни единици", "unitats administratives",
    "upravne jedinice", "správní jednotky", "administrative enheder",
    "administratieve eenheden", "administrative units",
    "haldusüksused", "hallinnolliset yksiköt",
    "unités administratives", "verwaltungseinheiten",
    "διοικητικές ενότητες", "közigazgatási egységek",
    "stjórnsýslueiningar", "unità amministrative",
    "administratīvas vienības", "administraciniai vienetai",
    "unitajiet amministrattivi", "administrative enheter",
    "jednostki administracyjne", "unidades administrativas",
    "unități administrative", "správne jednotky", "upravne enote",
    "administrativa enheter",
    # cp - Cadastral parcels
    "кадастрални парцели", "parcel·les cadastrals",
    "katastarske čestice", "katastrální parcely",
    "matrikulære parceller", "kadastrale percelen",
    "cadastral parcels", "katastriüksused", "kiinteistöt",
    "parcelles cadastrales",
    "flurstücke/grundstücke (katasterparzellen)",
    "γεωτεμάχια κτηματολογίου", "kataszteri parcellák",
    "landeignir og skikar", "parcelle catastali",
    "kadastrāli zemes gabali", "kadastro sklypai",
    "pakketti katastali", "eiendomsteiger", "działki katastralne",
    "parcelas cadastrais", "parcele cadastrale",
    "katastrálne parcely", "katastrske parcele",
    "parcelas catastrales", "fastighetsområden",
    # rs - Coordinate reference systems
    "координатни справочни системи",
    "sistemes de coordenades de referència",
    "koordinatni referentni sustavi",
    "souřadnicové referenční systémy", "koordinatsystemer",
    "systemen voor verwijzing door middel van coördinaten",
    "coordinate reference systems", "koordinaatsüsteemid",
    "koordinaattijärjestelmät", "référentiels de coordonnées",
    "koordinatenreferenzsysteme", "συστήματα συντεταγμένων",
    "koordinátarendszerek", "viðmiðunarhnitakerfi",
    "sistemi di coordinate", "koordinātu atskaites sistēmas",
    "koordinačių atskaitos sistemos",
    "sistemi ta' referenza ta' koordinati",
    "koordinatbasert referansesystem",
    "systemy odniesienia za pomocą współrzędnych",
    "sistemas de referencia",
    "sisteme de coordonate de referință",
    "súradnicové referenčné systémy",
    "referenčni koordinatni sistemi",
    "sistemas de coordenadas de referencia",
    "referenskoordinatsy",
    # gg - Geographical grid systems
    "географски координатни системи",
    "sistema de quadrícules geogràfiques",
    "sustavi geografskih mreža",
    "zeměpisné soustavy souřadnicových sítí",
    "geografiske kvadratnetsystemer", "geografisch rastersysteem",
    "geographical grid systems", "geograafilised ruutvõrgud",
    "paikannusruudustot", "systèmes de maillage géographique",
    "geografische gittersysteme", "συστήματα γεωγραφικού καννάβου",
    "földrajzi rácsrendszerek", "landfræðileg reitakerfi",
    "sistemi di griglie geografiche",
    "ģeogrāfisko koordinātu tīklu sistēmas",
    "geografinio tinklelio sistemos",
    "sistemi ta' grilji ġeografiċi",
    "geografiske rutenettsystemer", "systemy siatek geograficznych",
    "sistemas de quadrículas geográficas",
    "sisteme de caroiaj geografic", "geografické systémy sietí",
    "geografska koordinatna mreža",
    "sistema de cuadrículas geográficas",
    "geografiska rutnätssystem",
    # gn - Geographical names
    "географски наименования", "noms geogràfics", "geografska imena",
    "zeměpisné názvy", "stednavne", "geografische namen",
    "geographical names", "geograafilised nimed", "paikannimet",
    "dénominations géographiques", "geografische bezeichnungen",
    "τοπωνύμια", "földrajzi nevek", "örnefni", "nomi geografici",
    "toponīmi", "geografiniai pavadinimai", "ismijiet ġeografiċi",
    "stedsnavn", "nazwy geograficzne", "toponímia",
    "denumiri geografice", "zemepisné názvy", "zemljepisna imena",
    "nombres geográficos", "geografiska namn",
    # hy - Hydrography
    "хидрография", "hidrografia", "hidrografija", "vodopis",
    "hydrografi", "hydrografie", "hydrography", "hüdrograafia",
    "hydrografia", "hydrographie", "gewässernetz", "υδρογραφία",
    "vízrajz", "vatnafar", "idrografia", "hidrogrāfija",
    "idrografija", "hidrografía",
    # ps - Protected sites
    "защитени обекти", "llocs protegits", "zaštićena područja",
    "chráněná území", "beskyttede lokaliteter",
    "beschermde gebieden", "protected sites", "kaitsealused kohad",
    "suojellut alueet", "sites protégés", "schutzgebiete",
    "προστατευόμενες τοποθεσίες", "védett helyek", "verndarsvæði",
    "siti protetti", "aizsargājamas teritorijas",
    "saugomos teritorijos", "vernede områder", "obszary chronione",
    "sítios protegidos", "zone protejate", "chránené územia",
    "zavarovana območja", "lugares protegidos", "skyddade områden",
    # tn - Transport networks
    "транспортни мрежи", "xarxes de transport", "prometne mreže",
    "dopravní sítě", "transportnet", "vervoersnetwerken",
    "transport networks", "transpordivõrgud", "liikenneverkot",
    "réseaux de transport", "verkehrsnetze", "δίκτυα μεταφορών",
    "közlekedési hálózatok", "flutninganet", "reti di trasporto",
    "transporta tīkli", "transporto tinklai",
    "networks tat-trasport", "transportnett", "sieci transportowe",
    "redes de transporte", "rețele de transport", "dopravné siete",
    "prometna omrežja", "transportnät",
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
# ANNEX I DETECTION
# ============================================================

def _theme_anchor_is_annex_i(keywords):

    # INSPIRE theme reference such as
    # http://inspire.ec.europa.eu/theme/ad
    # carried by an anchor href or by keyword text.
    for keyword in keywords.findall("gmd:keyword", NS):

        # Anchor href variant.
        for anchor in keyword.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
            href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
            low = href.lower()
            if "inspire.ec.europa.eu" in low and "/theme/" in low:
                code = low.rsplit("/theme/", 1)[1].strip("/").split("/")[0]
                if code in ANNEX_I_THEME_CODES:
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


def _theme_name_is_annex_i(keywords):

    # Translated theme name as keyword value, combined with the
    # GEMET INSPIRE themes thesaurus.
    if not _thesaurus_is_gemet_inspire(keywords):
        return False

    for keyword in keywords.findall("gmd:keyword", NS):
        value = _normalise("".join(keyword.itertext()))
        if value in ANNEX_I_THEME_NAMES:
            return True

    return False


def is_annex_i(root):

    # A record is Annex I if any MD_Keywords block carries an
    # Annex I theme, detected by INSPIRE theme reference or by a
    # translated theme name with the GEMET INSPIRE themes thesaurus.
    for keywords in root.iter(f"{{{GMD_NAMESPACE}}}MD_Keywords"):

        if _theme_anchor_is_annex_i(keywords):
            return True

        if _theme_name_is_annex_i(keywords):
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
    Return a tuple (is_annex_i_dataset, is_conformant).

    is_annex_i_dataset : the record is a dataset/series whose theme
                         belongs to INSPIRE Annex I.
    is_conformant      : that record is also conformant to the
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

    if not is_annex_i(root):
        return False, False

    return True, is_conformant(root)


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    xml_files = sorted(input_dir.rglob("*.xml"))

    annex_i_total = 0
    conformant_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        is_annex_i_dataset, is_conformant = classify(xml_file)

        if is_annex_i_dataset:
            annex_i_total += 1

            if is_conformant:
                conformant_total += 1

    return annex_i_total, conformant_total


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

    annex_i_total, conformant_total = scan_metadata(
        INPUT_DIR
    )

    # Percentage of conformant Annex I data sets, rounded to the
    # nearest integer. If there are no Annex I data sets, it is 0.
    if annex_i_total > 0:
        percentage = round(
            conformant_total / annex_i_total * 100
        )
    else:
        percentage = 0

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSi2.1 - CONFORMITY OF ANNEX I SPATIAL DATA SETS")
    print("Commission Regulation (EU) No 1089/2010")
    print("=" * 60)
    print(f"Annex I spatial data sets          : {annex_i_total}")
    print(f"Conformant Annex I data sets       : {conformant_total}")
    print("-" * 60)
    print(f"DSi2.1 (conformant %)              : {percentage}")
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI21_CELL: percentage},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI21_CELL} = {percentage}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi2.1 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

