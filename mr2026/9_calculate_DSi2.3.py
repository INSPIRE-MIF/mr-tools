import xml.etree.ElementTree as ET
from pathlib import Path

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================
#
# DSi2.3 restricts DSi2 (conformity to Commission Regulation (EU)
# No 1089/2010) to the spatial data sets whose theme belongs to
# INSPIRE Annex III.
#
# The conformity check is identical to 6_calculate_DSi2_Jordi.py:
# a DQ_ConformanceResult whose specification title contains
# "1089/2010" AND whose own gmd:pass/gco:Boolean is true.
#
# The reported percentage is computed over the Annex III subset:
#   DSi2.3 = conformant Annex III data sets / Annex III data sets * 100

# Root folder where 0_download_csw_iso19139.py stored the
# metadata (including the part_XXXX subfolders).
INPUT_DIR = Path("metadata")

# Summary workbook and the cell holding the DSi2.3 value.
SUMMARY_FILE = Path("summary.xlsx")
DSI23_CELL = "B21"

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
# ANNEX III THEME DEFINITIONS
# ============================================================
#
# The twenty-one INSPIRE Annex III themes and their codes:
#   af Agricultural and aquaculture facilities
#   am Area management/restriction/regulation zones & reporting units
#   ac Atmospheric conditions
#   br Bio-geographical regions
#   bu Buildings
#   er Energy resources
#   ef Environmental monitoring facilities
#   hb Habitats and biotopes
#   hh Human health and safety
#   lu Land use
#   mf Meteorological geographical features
#   mr Mineral resources
#   nz Natural risk zones
#   of Oceanographic geographical features
#   pd Population distribution - demography
#   pf Production and industrial facilities
#   sr Sea regions
#   so Soil
#   sd Species distribution
#   su Statistical units
#   us Utility and governmental services
#
# A record belongs to Annex III when it carries one of these
# themes. This mirrors the historical SQL filter, which detects
# the theme either by the INSPIRE theme reference (http://.../
# inspire.ec.europa.eu/.../theme/<code>, the "theme_xx" markers)
# or by the translated theme name combined with the GEMET INSPIRE
# themes thesaurus.

# INSPIRE theme URI codes (language-independent) for Annex III.
ANNEX_III_THEME_CODES = {
    "af", "am", "ac", "br", "bu", "er", "ef", "hb", "hh", "lu",
    "mf", "mr", "nz", "of", "pd", "pf", "sr", "so", "sd", "su",
    "us",
}

# Translated theme names (lower-case) taken from the historical
# query, grouped per Annex III theme. Matching any of these keyword
# values together with the GEMET INSPIRE themes thesaurus marks
# the record as Annex III.
ANNEX_III_THEME_NAMES = {
    # af - Agricultural and aquaculture facilities
    "селскостопански и водностопански съоръжения",
    "instal·lacions agrícoles i d'aqüicultura",
    "sustavi za poljoprivredu i akvakulturu",
    "zemědělská a akvakulturní zařízení",
    "landbrugs- og akvakulturanlæg",
    "faciliteiten voor landbouw en aquacultuur",
    "agricultural and aquaculture facilities",
    "põllumajandus- ja vesiviljelusrajatised",
    "maatalous- ja vesiviljelylaitokset",
    "installations agricoles et aquacoles",
    "landwirtschaftliche anlagen und aquakulturanlagen",
    "γεωργικές εγκαταστάσεις και εγκαταστάσεις υδατοκαλλιέργειας",
    "mezőgazdasági és akvakultúra-ágazati létesítmények",
    "aðstaða fyrir landbúnað og lagareldi",
    "impianti agricoli e di acquacoltura",
    "lauksaimniecības un akvakultūras iekārtas",
    "žemės ūkio ir akvakultūros infrastruktūra",
    "faċilitajiet agrikoli u ta' l-akwakultura",
    "anlegg for landbruk og akvakultur",
    "obiekty rolnicze oraz akwakultury",
    "instalações agrícolas e aquícolas",
    "instalații agricole și pentru acvacultură",
    "poľnohospodárske zariadenia a zariadenia akvakultúry",
    "objekti in naprave za kmetijstvo in ribogojstvo",
    "instalaciones agrícolas y de acuicultura",
    "jordbruks- och vattenbruksanläggnin",
    # am - Area management / restriction / regulation zones
    "управление на територията/ограничени/регулирани зони и отчетни единици",
    "zones subjectes a ordenació, a restriccions o reglamentacions i unitats de notificació.",
    "područja upravljanja/zaštićena područja/uređena područja i jedinice za izvješćivanje",
    "správní oblasti/chráněná pásma/regulovaná území a jednotky podávající hlášení",
    "forvaltede og regulerede områder samt områder med brugsbegrænsning og indberetningsenheder",
    "gebiedsbeheer, gebieden waar beperkingen gelden, gereguleerde gebieden en rapportage-eenheden",
    "area management/restriction/regulation zones and reporting units",
    "üldplaneering/piirangu-/reguleeritud tsoonid ja aruandlusüksused",
    "aluesuunnittelun, rajoitusten ja sääntelyn piiriin kuuluvat alueet ja raportointiyksiköt",
    "zones de gestion, de restriction ou de réglementation et unités de déclaration",
    "bewirtschaftungsgebiete/schutzgebiete/geregelte gebiete und berichterstattungseinheiten",
    "ζώνες διαχείρισης/περιορισμού/ρύθμισης εκτάσεων και μονάδες αναφοράς",
    "területgazdálkodási/-korlátozási/-szabályozási övezetek és adatszolgáltató egységek",
    "svæði sem lúta stjórnun/takmörkunum/reglugerðum og skýrslugjafareiningar",
    "zone sottoposte a gestione/limitazioni/regolamentazione e unità con obbligo di comunicare dati",
    "apgabala pārvaldības/ierobežojumu/reglamentētas zonas un ziņošanas vienības",
    "tvarkomos teritorijos, ribojamos ir reglamentuojamos zonos bei vienetai, už kuriuos atsiskaitoma",
    "amministrazzjoni ta' 'żoni/restrizzjoni/żoni regolati u unitajiet ta' rapportar",
    "rapporteringsenheter og områder med særlig forvaltning eller restriksjoner",
    "gospodarowanie obszarem/strefy ograniczone/regulacyjne oraz jednostki sprawozdawcze",
    "zonas de gestão/restrição/regulamentação e unidades de referência",
    "zone de administrare/restricție/reglementare și unități de raportare",
    "spravované/obmedzené/regulované zóny a jednotky podávajúce správy",
    "območja upravljanja/zaprta območja/regulirana območja in poročevalske enote",
    "zonas sujetas a ordenación, a restricciones o reglamentaciones y unidades de notificación",
    "områden med särskild förvaltning/begränsningar/reglering samt enheter för rapportering",
    # ac - Atmospheric conditions
    "атмосферни условия", "condicions atmosfèriques",
    "atmosferski uvjeti", "stav ovzduší", "atmosfæriske forhold",
    "atmosferische omstandigheden", "atmospheric conditions",
    "atmosfääritingimused", "ilmakehän tila",
    "conditions atmosphériques", "atmosphärische bedingungen",
    "ατμοσφαιρικές συνθήκες", "légköri viszonyok",
    "skilyrði í lofthjúp", "condizioni atmosferiche",
    "atmosfēras apstākļi", "atmosferos sąlygos",
    "kondizzjonijiet atmosferiċi", "warunki atmosferyczne",
    "condições atmosféricas", "condiții atmosferice",
    "atmosférické podmienky", "ozračje",
    "condiciones atmosféricas", "atmosfäriska förhållanden",
    # br - Bio-geographical regions
    "биогеографски региони", "regions biogeogràfiques",
    "biogeografske regije", "bioregiony",
    "biogeografiske regioner", "biogeografische gebieden",
    "bio-geographical regions", "bio-geograafilised piirkonnad",
    "biomaantieteelliset alueet", "régions biogéographiques",
    "biogeografische regionen", "βιογεωγραφικές περιοχές",
    "biogeográfiai régiók", "líflandfræðileg svæði",
    "regioni biogeografiche", "bioģeogrāfiskie reģioni",
    "biogeografiniai regionai", "reġjuni bijo-ġeografiċi",
    "biogeografiske områder", "regiony biogeograficzne",
    "regiões biogeográficas", "regiuni biogeografice",
    "biogeografické regióny", "regiones biogeográficas",
    "biogeografiska regioner",
    # bu - Buildings
    "сгради", "edificis", "zgrade", "budovy", "bygninger",
    "gebouwen", "buildings", "ehitised", "rakennukset",
    "bâtiments", "gebäude", "κτίρια", "épületek",
    "mannvirki og byggingar", "edifici", "ēkas", "pastatai",
    "bini", "budynki", "edifícios", "clădiri", "stavby",
    "stavbe", "edificios", "byggnader",
    # er - Energy resources
    "енергийни източници", "recursos energètics",
    "izvori energije", "energetické zdroje", "energiressourcer",
    "energiebronnen", "energy resources", "energiaressursid",
    "energiavarat", "sources d'énergie", "energiequellen",
    "ενεργειακοί πόροι", "energiaforrások", "orkuauðlindir",
    "risorse energetiche", "enerģijas resursi",
    "energijos ištekliai", "riżorsi ta' enerġija",
    "energiressurser", "zasoby energetyczne",
    "recursos energéticos", "resurse energetice",
    "zdroje energie", "energetski viri", "energiresurser",
    # ef - Environmental monitoring facilities
    "съоръжения за управление на околната среда",
    "instal·lacions d'observació del medi ambient",
    "sustavi za nadzor okoliša",
    "zařízení pro sledování životního prostředí",
    "miljøovervågningsfaciliteter",
    "milieubewakingsvoorzieningen",
    "environmental monitoring facilities",
    "keskkonnaseirerajatised",
    "ympäristön tilan seurantalaitteet",
    "installations de suivi environnemental",
    "umweltüberwachung",
    "εγκαταστάσεις παρακολούθησης του περιβάλλοντος",
    "környezetvédelmi monitoringlétesítmények",
    "umhverfisvöktunaraðstaða", "impianti di monitoraggio ambientale",
    "vides monitoringa iekārtas", "aplinkos stebėsenos priemonės",
    "faċilitajiet ta' monitoraġġ ambjentali",
    "anlegg for miljøovervåking",
    "urządzenia do monitorowania środowiska",
    "instalações de monitorização do ambiente",
    "instalații de supraveghere a mediului",
    "zariadenia na monitorovanie životného prostredia",
    "naprave in objekti za monitoring okolja",
    "instalaciones de observación del medio ambiente",
    "anläggningar för miljöövervakning",
    # hb - Habitats and biotopes
    "местообитания и биотопи", "hàbitats i biòtops",
    "staništa i biotopi", "stanoviště a biotopy",
    "levesteder og biotoper", "habitats en biotopen",
    "habitats and biotopes", "elupaigad ja biotoobid",
    "elinympäristöt ja biotoopit", "habitats et biotopes",
    "lebensräume und biotope", "ενδιαιτήματα και βιότοποι",
    "élőhelyek és biotópok", "búsvæði og lífvist",
    "habitat e biotopi", "dzīvotnes un biotopi",
    "buveinės ir biotopai", "l-abitati naturali u l-bijotopi",
    "habitater og biotoper",
    "siedliska i obszary przyrodniczo jednorodne",
    "habitats e biótopos", "habitate și biotopuri",
    "habitaty a biotopy", "habitati in biotopi",
    "hábitats y biotopos", "naturtyper och biotoper",
    # hh - Human health and safety
    "здраве и безопасност на човека", "salut i seguretat humanes",
    "ljudsko zdravlje i sigurnost", "lidské zdraví a bezpečnost",
    "sikkerhed", "menselijke gezondheid en veiligheid",
    "human health and safety", "inimeste tervis ja ohutus",
    "väestön terveys ja turvallisuus",
    "santé et sécurité des personnes",
    "gesundheit und sicherheit", "ανθρώπινη υγεία και ασφάλεια",
    "emberi egészség és biztonság", "heilbrigði og öryggi manna",
    "salute umana e sicurezza", "cilvēku veselība un drošība",
    "žmonių sveikata ir sauga", "is-saħħa u s-siġurtà tal-bniedem",
    "menneskers helse og sikkerhet",
    "zdrowie i bezpieczeństwo ludzi", "saúde humana e segurança",
    "sănătate și siguranță umană", "ľudské zdravie a bezpečnosť",
    "zdravje in varnost prebivalstva", "salud y seguridad humanas",
    "människors hälsa och säkerhet",
    # lu - Land use
    "ползване на земята", "ús del sòl", "korištenje zemljišta",
    "využití území", "arealanvendelse", "landgebruik",
    "land use", "maakasutus", "maankäyttö", "usage des sols",
    "bodennutzung", "χρήσεις γης", "földhasználat", "landnotkun",
    "utilizzo del territorio", "zemes izmantošana",
    "žemės naudojimas", "użu ta' l-art", "arealbruk",
    "zagospodarowanie przestrzenne", "uso do solo",
    "utilizarea terenului", "využitie územia",
    "namenska raba tal", "uso del suelo", "markanvändning",
    # mf - Meteorological geographical features
    "метеорологични географски характеристики",
    "aspectes geogràfics de caràcter meteorològic",
    "meteorološko-geografska obilježja",
    "zeměpisné meteorologické prvky",
    "meteorologisk-geografiske forhold",
    "meteorologische geografische kenmerken",
    "meteorological geographical features",
    "meteoroloogilis-geograafilised tunnusjooned",
    "ilmaston maantieteelliset ominaispiirteet",
    "caractéristiques géographiques météorologiques",
    "meteorologisch-geografische kennwerte",
    "μετεωρολογικά γεωγραφικά χαρακτηριστικά",
    "meteorológiai földrajzi jellemzők",
    "veðurfræðilegar landfræðifitjur",
    "elementi geografici meteorologici",
    "meteoroloģiski ģeogrāfiskie raksturlielumi",
    "meteorologinės geografinės sąlygos",
    "karatteristiċi ġeografiċi meteoroloġiċi",
    "meteorologiske geografiske forhold",
    "warunki meteorologiczno-geograficzne",
    "características geometeorológicas",
    "caracteristici geografice meteorologice",
    "meteorologické geografické prvky",
    "meteorološke značilnosti",
    "aspectos geográficos de carácter meteorológico",
    "geografiska meteorologiska förhållanden",
    # mr - Mineral resources
    "минерални ресурси", "recursos minerals", "izvori minerala",
    "nerostné suroviny", "mineralressourcer", "minerale bronnen",
    "mineral resources", "maavarad", "mineraalivarat",
    "ressources minérales", "mineralische bodenschätze",
    "ορυκτοί πόροι", "ásványi nyersanyagok", "jarðefnaauðlindir",
    "risorse minerarie", "derīgo izrakteņu resursi",
    "naudingosios iškasenos", "riżorsi minerali",
    "mineralressurser", "zasoby mineralne", "recursos minerais",
    "resurse minerale", "zdroje nerastných surovín",
    "mineralni viri", "recursos minerales", "mineralfyndigheter",
    # nz - Natural risk zones
    "природни рискови зони", "zones de riscos naturals",
    "područja prirodnih opasnosti",
    "oblasti ohrožené přírodními riziky",
    "områder med naturlige risici", "gebieden met natuurrisico's",
    "natural risk zones", "looduslikud ohutsoonid",
    "luonnonriskialueet", "zones à risque naturel",
    "gebiete mit naturbedingten risiken", "ζώνες φυσικών κινδύνων",
    "természeti kockázati zónák", "náttúruleg áhættusvæði",
    "zone a rischio naturale", "dabas apdraudējuma zonas",
    "gamtinių pavojų zonos", "żoni ta' riskju naturali",
    "områder med naturbetingede farer",
    "strefy zagrożenia naturalnego", "zonas de risco natural",
    "zone de risc natural", "zóny prírodného rizika",
    "območja nevarnosti naravnih nesreč",
    "zonas de riesgos naturales", "naturliga riskområden",
    # of - Oceanographic geographical features
    "океанографски географски характеристики",
    "aspectes geogràfics oceanogràfics",
    "oceanografsko-geografska obilježja",
    "zeměpisné oceánografické prvky",
    "oceanografiske/geografiske forhold",
    "oceanografische geografische kenmerken",
    "oceanographic geographical features",
    "okeanograafilis-geograafilised tunnusjooned",
    "merentutkimuksen maantieteelliset ominaispiirteet",
    "caractéristiques géographiques océanographiques",
    "ozeanografisch-geografische kennwerte",
    "ωκεανογραφικά γεωγραφικά χαρακτηριστικά",
    "oceanográfiai földrajzi jellemzők",
    "haffræðilegar landfræðifitjur",
    "elementi geografici oceanografici",
    "okeanogrāfiski ģeogrāfiskie raksturlielumi",
    "okeanografinės geografinės sąlygos",
    "karatteristiċi ġeografiċi oċeanografiċi",
    "oseanografiske geografiske forhold",
    "warunki oceanograficzno-geograficzne",
    "características oceanográficas",
    "caracteristici geografice oceanografice",
    "oceánografické geografické prvky",
    "oceanogeografske značilnosti",
    "rasgos geográficos oceanográficos",
    "geografiska oceanografiska förhållanden",
    # pd - Population distribution - demography
    "разпределение на населението — демография",
    "distribució de la població - demografia",
    "rasprostranjenost stanovništva – demografija",
    "rozložení obyvatelstva – demografie",
    "befolkningsfordeling — demografi",
    "spreiding van de bevolking — demografie",
    "population distribution — demography",
    "elanikkonna jaotumine – demograafia",
    "väestöjakauma – demografia",
    "répartition de la population — démographie",
    "verteilung der bevölkerung — demografie",
    "κατανομή πληθυσμού — δημογραφία",
    "a népesség eloszlása – demográfia",
    "mannfjöldadreifing - lýðfræði",
    "distribuzione della popolazione — demografia",
    "iedzīvotāju sadalījums – demogrāfija",
    "gyventojų pasiskirstymas – demografija",
    "distribuzzjoni tal-popolazzjoni – demografija",
    "befolkningsfordeling",
    "rozmieszczenie ludności – demografia",
    "distribuição da população — demografia",
    "repartizarea populației – demografie",
    "rozmiestnenie obyvateľstva – demografia",
    "porazdelitev prebivalstva – demografski podatki",
    "distribución de la población — demografía",
    "befolkningsfördelning – demografi",
    # pf - Production and industrial facilities
    "производствени и промишлени съоръжения",
    "instal·lacions de producció i industrials",
    "proizvodna i industrijska postrojenja",
    "výrobní a průmyslová zařízení",
    "produktions- og industrifaciliteter",
    "faciliteiten voor productie en industrie",
    "production and industrial facilities",
    "tootmis- ja tööstusrajatised",
    "tuotanto- ja teollisuuslaitokset",
    "lieux de production et sites industriels",
    "produktions- und industrieanlagen",
    "εγκαταστάσεις παραγωγής και βιομηχανικές εγκαταστάσεις",
    "termelő és ipari létesítmények",
    "framleiðslu- og iðnaðaraðstaða",
    "produzione e impianti industriali",
    "ražošanas un rūpniecības iekārtas",
    "gamybos ir pramonės įrenginiai",
    "faċilitajiet ta' produzzjoni u industrijali",
    "produksjons- og industrianlegg",
    "obiekty produkcyjne i przemysłowe",
    "instalações industriais e de produção",
    "instalații de producție și industriale",
    "výrobné a priemyselné zariadenia",
    "proizvodni in industrijski objekti in naprave",
    "instalaciones de producción e industriales",
    "produktions- och industrianläggningar",
    # sr - Sea regions
    "морски региони", "regions marines", "morske regije",
    "mořské oblasti", "havområder", "zeegebieden",
    "sea regions", "merepiirkonnad", "merialueet",
    "régions maritimes", "meeresregionen", "θαλάσσιες περιοχές",
    "tengeri régiók", "innhafsvæði", "regioni marine",
    "jūru reģioni", "jūrų regionai", "reġjuni tal-baħar",
    "regiony morskie", "regiões marinhas", "regiuni maritime",
    "morské regióny", "regiones marinas", "havsområden",
    # so - Soil
    "почва", "sòl", "tlo", "půda", "jord", "bodem", "soil",
    "pinnas", "maaperä", "sols", "boden", "έδαφος", "talaj",
    "jarðvegur", "suolo", "augsne", "dirvožemis", "ħamrija",
    "jordarter", "gleba", "solo", "soluri", "pôda", "tla",
    "suelo", "mark",
    # sd - Species distribution
    "разпределение на видовете", "distribució de les espècies",
    "rasprostranjenost vrsta", "rozložení druhů", "artsfordeling",
    "spreiding van soorten", "species distribution",
    "liikide jaotumine", "lajien levinneisyys",
    "répartition des espèces", "verteilung der arten",
    "κατανομή ειδών", "a fajok megoszlása", "útbreiðsla tegunda",
    "distribuzione delle specie", "sugu izplatība",
    "rūšių pasiskirstymas", "distribuzzjoni ta' l-ispeċi",
    "rozmieszczenie gatunków", "distribuição das espécies",
    "repartizarea speciilor", "výskyt druhov",
    "porazdelitev vrst", "distribución de las especies",
    "arters utbredning",
    # su - Statistical units
    "статистически единици", "unitats estadístiques",
    "prostorne jedinice za statistiku", "statistické jednotky",
    "statistiske enheder", "statistische eenheden",
    "statistical units", "statistilised üksused",
    "tilastoyksiköt", "unités statistiques",
    "statistische einheiten", "στατιστικές μονάδες",
    "statisztikai egységek", "tölfræðilegar einingar",
    "unità statistiche", "statistikas vienības",
    "statistiniai vienetai", "unitajiet statistiċi",
    "statistiske enheter", "jednostki statystyczne",
    "unidades estatísticas", "unități statistice",
    "štatistické jednotky", "statistični okoliši",
    "unidades estadísticas", "statistiska enheter",
    # us - Utility and governmental services
    "комунално-битови и обществени услуги",
    "serveis d'utilitat pública i estatals",
    "komunalne i javne usluge",
    "veřejné služby a služby veřejné správy",
    "offentlig forsyningsvirksomhed og offentlige tjenesteydelser",
    "nutsdiensten en overheidsdiensten",
    "utility and governmental services",
    "kommunaal- ja riiklikud teenused",
    "yleishyödylliset ja muut julkiset palvelut",
    "services d'utilité publique et services publics",
    "versorgungswirtschaft und staatliche dienste",
    "επιχειρήσεις κοινής ωφελείας και κρατικές υπηρεσίες",
    "közüzemi és közszolgáltatások",
    "veitur og þjónusta á vegum stjórnvalda",
    "servizi di pubblica utilità e servizi amministrativi",
    "komunālie un valsts dienesti",
    "komunalinės įmonės ir valstybės tarnybos",
    "servizzi ta' utilità u tal-gvern",
    "allmennyttige og offentlige tjenester",
    "usługi użyteczności publicznej i służby państwowe",
    "serviços de utilidade pública e do estado",
    "servicii de utilitate publică și servicii publice",
    "verejné a štátne služby", "komunalne in javne storitve",
    "servicios de utilidad pública y estatales",
    "allmännyttiga och offentliga tjänster",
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
# ANNEX III DETECTION
# ============================================================

def _theme_anchor_is_annex_iii(keywords):

    # INSPIRE theme reference such as
    # http://inspire.ec.europa.eu/theme/af
    # carried by an anchor href.
    for keyword in keywords.findall("gmd:keyword", NS):

        for anchor in keyword.iter(f"{{{GMX_NAMESPACE}}}Anchor"):
            href = anchor.attrib.get(f"{{{XLINK_NAMESPACE}}}href", "")
            low = href.lower()
            if "inspire.ec.europa.eu" in low and "/theme/" in low:
                code = low.rsplit("/theme/", 1)[1].strip("/").split("/")[0]
                if code in ANNEX_III_THEME_CODES:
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


def _theme_name_is_annex_iii(keywords):

    # Translated theme name as keyword value, combined with the
    # GEMET INSPIRE themes thesaurus.
    if not _thesaurus_is_gemet_inspire(keywords):
        return False

    for keyword in keywords.findall("gmd:keyword", NS):
        value = _normalise("".join(keyword.itertext()))
        if value in ANNEX_III_THEME_NAMES:
            return True

    return False


def is_annex_iii(root):

    # A record is Annex III if any MD_Keywords block carries an
    # Annex III theme, detected by INSPIRE theme reference or by a
    # translated theme name with the GEMET INSPIRE themes thesaurus.
    for keywords in root.iter(f"{{{GMD_NAMESPACE}}}MD_Keywords"):

        if _theme_anchor_is_annex_iii(keywords):
            return True

        if _theme_name_is_annex_iii(keywords):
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
    Return a tuple (is_annex_iii_dataset, is_conformant).

    is_annex_iii_dataset : the record is a dataset/series whose
                           theme belongs to INSPIRE Annex III.
    is_conformant        : that record is also conformant to the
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

    if not is_annex_iii(root):
        return False, False

    return True, is_conformant(root)


# ============================================================
# SCAN ALL METADATA FILES
# ============================================================

def scan_metadata(input_dir):

    xml_files = sorted(input_dir.rglob("*.xml"))

    annex_iii_total = 0
    conformant_total = 0

    for xml_file in xml_files:

        # Skip the capabilities document, it is not a record.
        if xml_file.name == "GetCapabilities.xml":
            continue

        is_annex_iii_dataset, is_conformant = classify(xml_file)

        if is_annex_iii_dataset:
            annex_iii_total += 1

            if is_conformant:
                conformant_total += 1

    return annex_iii_total, conformant_total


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

    annex_iii_total, conformant_total = scan_metadata(
        INPUT_DIR
    )

    # Percentage of conformant Annex III data sets, rounded to the
    # nearest integer. If there are no Annex III data sets, it is 0.
    if annex_iii_total > 0:
        percentage = round(
            conformant_total / annex_iii_total * 100
        )
    else:
        percentage = 0

    # --------------------------------------------------------
    # REPORT
    # --------------------------------------------------------

    print("=" * 60)
    print("DSi2.3 - CONFORMITY OF ANNEX III SPATIAL DATA SETS")
    print("Commission Regulation (EU) No 1089/2010")
    print("=" * 60)
    print(f"Annex III spatial data sets        : {annex_iii_total}")
    print(f"Conformant Annex III data sets     : {conformant_total}")
    print("-" * 60)
    print(f"DSi2.3 (conformant %)              : {percentage}")
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK
    # --------------------------------------------------------

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {DSI23_CELL: percentage},
        )

        print()
        print(
            f"Updated {SUMMARY_FILE} "
            f"cell {DSI23_CELL} = {percentage}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "DSi2.3 value was not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

