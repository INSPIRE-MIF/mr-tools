import requests
import xml.etree.ElementTree as ET
from pathlib import Path
import json
import os
import re
import shutil
import time
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit

from xlsx_summary import update_cells


# ============================================================
# CONFIGURATION
# ============================================================

# CSV file with the countries and their CSW service URL.
# First column: country name, second column: service URL.
COUNTRIES_FILE = Path("countries_config.csv")

# Endpoint used for the CSW requests. It is not static anymore:
# it is set at startup from the country chosen in the menu
# (see select_country / main). The query string of the URL read
# from the CSV is removed, because the requests add their own
# parameters.
CSW_URL = None

# Full service URL as read from the CSV (after fixing common typos,
# see normalise_service_url). It is the value written in the
# summary workbook (Endpoint URL).
SERVICE_URL = None

OUTPUT_DIR = Path("metadata")

PAGE_SIZE = 100

# Values of the GetRecords "typeNames" parameter, in the order in
# which they are tried. Most ISO 19139 catalogues accept
# gmd:MD_Metadata, but some (for example the Italian RNDT) only
# declare csw:Record and answer HTTP 400 to gmd:MD_Metadata. In both
# cases the records are returned in ISO 19139 because outputSchema
# is always the GMD schema. The first value accepted by the server
# is used for the whole download (see choose_type_names).
TYPE_NAMES_CANDIDATES = (
    "gmd:MD_Metadata",
    "csw:Record",
)

# Value in use. It is set by choose_type_names before the download.
TYPE_NAMES = TYPE_NAMES_CANDIDATES[0]

# Maximum number of metadata files stored in each subfolder
FILES_PER_SUBDIR = 500

# Summary workbook and the cells for the endpoint URL (row 1)
# and the harvest date/time (row 2).
SUMMARY_FILE = Path("summary.xlsx")
SUMMARY_ENDPOINT_CELL = "B1"
SUMMARY_DATE_CELL = "B2"

ISO19139_SCHEMA = "http://www.isotc211.org/2005/gmd"

CSW_NAMESPACE = "http://www.opengis.net/cat/csw/2.0.2"
GMD_NAMESPACE = "http://www.isotc211.org/2005/gmd"
GMI_NAMESPACE = "http://www.isotc211.org/2005/gmi"
OWS_NAMESPACE = "http://www.opengis.net/ows"

NS = {
    "csw": CSW_NAMESPACE,
    "gmd": GMD_NAMESPACE,
    "ows": OWS_NAMESPACE,
}

# Name of the subfolders created by save_metadata (part_0001, ...)
PART_FOLDER_PATTERN = re.compile(r"part_\d{4}")

# Files, inside OUTPUT_DIR, that let an interrupted download resume
# (see the PROGRESS section). They are not .xml files, so the
# indicator scripts ignore them.
#   - state  : country, endpoint, typeNames and the position of the
#              next page to request, updated after every page
#   - journal: one JSON line per saved record (identifier + file),
#              written right after the record is saved
STATE_FILE_NAME = "download_state.json"
JOURNAL_FILE_NAME = "download_journal.jsonl"

# Output folders of 10_accessibility.py. They hold the link-check
# results of the previous download, so they are deleted together
# with it (the name is matched case-insensitively: view, View, ...).
ACCESSIBILITY_DIRS = ("view", "download")


# ============================================================
# HTTP SESSION
# ============================================================

session = requests.Session()

session.headers.update({
    "User-Agent": "CSW Metadata Downloader/1.0"
})


# ============================================================
# HTTP ERRORS
# ============================================================

def describe_error_body(content):
    """
    Return a short text explaining why the server refused the
    request: the ows:ExceptionText of an OGC exception report when
    there is one, otherwise the beginning of the response body.
    """

    try:

        root = ET.fromstring(content)

        texts = [
            (node.text or "").strip()
            for node in root.iter(f"{{{OWS_NAMESPACE}}}ExceptionText")
        ]

        texts = [text for text in texts if text]

        if texts:
            return " | ".join(texts)

    except ET.ParseError:

        pass

    text = " ".join(
        content.decode("utf-8", errors="ignore").split()
    )

    return text[:300]


def check_response(response):
    """
    Like response.raise_for_status(), but the error message also
    carries the explanation sent by the server in the body of the
    response, which requests does not show by default.
    """

    try:

        response.raise_for_status()

    except requests.exceptions.HTTPError as error:

        detail = describe_error_body(response.content)

        if detail:

            raise requests.exceptions.HTTPError(
                f"{error} - server message: {detail}",
                response=response,
            ) from error

        raise


# ============================================================
# GET CAPABILITIES
# ============================================================

def get_capabilities():

    params = {
        "service": "CSW",
        "version": "2.0.2",
        "request": "GetCapabilities"
    }

    print("Reading CSW capabilities...")

    response = session.get(
        CSW_URL,
        params=params,
        timeout=120
    )

    check_response(response)

    return response.content


# ============================================================
# CHECK ISO 19139 SUPPORT
# ============================================================

def check_iso19139_support(xml_data):

    # The capabilities document is only searched as text, so a
    # response that is not valid XML (for example an HTML error page)
    # does not raise here: it is simply reported as "not supported".
    xml_text = xml_data.decode(
        "utf-8",
        errors="ignore"
    )

    if ISO19139_SCHEMA in xml_text:

        print("ISO 19139 / GMD output schema detected.")

        return True

    print("WARNING: ISO 19139 / GMD output schema was not found")
    print("in the CSW capabilities document.")

    return False


# ============================================================
# SAFE FILE NAME
# ============================================================

def safe_filename(value):

    if not value:
        return None

    value = value.strip()

    # Remove characters unsuitable for filenames
    value = re.sub(
        r'[<>:"/\\|?*]',
        "_",
        value
    )

    value = re.sub(
        r"\s+",
        "_",
        value
    )

    return value[:200]


# ============================================================
# EXTRACT METADATA ID
# ============================================================

def get_metadata_identifier(metadata):

    # ISO 19139:
    #
    # <gmd:fileIdentifier>
    #     <gco:CharacterString>...</gco:CharacterString>
    # </gmd:fileIdentifier>

    file_identifier = metadata.find(
        f"{{{GMD_NAMESPACE}}}fileIdentifier"
    )

    if file_identifier is not None:

        # Search recursively for text
        text = "".join(
            file_identifier.itertext()
        ).strip()

        if text:
            return text

    return None


# ============================================================
# GET RECORDS
# ============================================================

def get_records(start_position, type_names=None, max_records=None):

    params = {
        "service": "CSW",
        "version": "2.0.2",
        "request": "GetRecords",

        "typeNames": type_names or TYPE_NAMES,

        "elementSetName": "full",

        "resultType": "results",

        "startPosition": start_position,

        "maxRecords": max_records or PAGE_SIZE,

        "outputFormat": "application/xml",

        "outputSchema": ISO19139_SCHEMA,
    }

    print(
        f"Requesting records starting at "
        f"{start_position}..."
    )

    response = session.get(
        CSW_URL,
        params=params,
        timeout=180
    )

    check_response(response)

    return response.content


def choose_type_names():
    """
    Find which "typeNames" value the server accepts for GetRecords,
    trying TYPE_NAMES_CANDIDATES in order with a request for a single
    record, and keep it in TYPE_NAMES.

    A candidate is discarded when the server answers with an HTTP
    client error, an OGC exception or something that is not XML.
    Network problems (timeout, connection refused, ...) are not
    related to the parameter and are raised immediately.
    """

    global TYPE_NAMES

    last_error = None

    for candidate in TYPE_NAMES_CANDIDATES:

        try:

            xml_data = get_records(
                1,
                type_names=candidate,
                max_records=1,
            )

            root = ET.fromstring(xml_data)

            exception = root.find(
                ".//ows:ExceptionText",
                NS
            )

            if exception is not None:

                raise RuntimeError(
                    "CSW error: "
                    + (exception.text or "Unknown error")
                )

        except (
            requests.exceptions.HTTPError,
            ET.ParseError,
            RuntimeError,
        ) as error:

            print(
                f"typeNames={candidate} not accepted by the "
                f"server: {error}"
            )

            last_error = error

            continue

        TYPE_NAMES = candidate

        print(f"Using typeNames={candidate}")

        return

    raise last_error


# ============================================================
# EXTRACT ISO 19139 RECORDS
# ============================================================

def is_metadata_record(element):
    """
    True when element is an ISO 19139 metadata record.

    Besides the standard gmd:MD_Metadata, national profiles use their
    own root element with the same content, for example the Swiss
    profile of geocat.ch (Switzerland, Liechtenstein) returns
    gmd:CHE_MD_Metadata, and ISO 19115-2 records are gmi:MI_Metadata.
    Any element of the gmd or gmi namespace whose name ends with
    "MD_Metadata" or "MI_Metadata" is accepted.
    """

    tag = element.tag

    if not isinstance(tag, str) or not tag.startswith("{"):
        return False

    namespace, local = tag[1:].split("}", 1)

    return (
        namespace in (GMD_NAMESPACE, GMI_NAMESPACE)
        and local.endswith(("MD_Metadata", "MI_Metadata"))
    )


def extract_metadata_records(xml_data):

    root = ET.fromstring(xml_data)

    search_results = root.find(".//csw:SearchResults", NS)

    parent = search_results if search_results is not None else root

    # The records are the direct children of csw:SearchResults. Looking
    # only there avoids counting a record nested inside another one.
    records = [child for child in parent if is_metadata_record(child)]

    if not records:

        # Fallback for unusual responses: search the whole document.
        records = [
            element for element in root.iter()
            if is_metadata_record(element)
        ]

    return records


# ============================================================
# SAVE METADATA
# ============================================================

def save_metadata(metadata, index):

    identifier = get_metadata_identifier(
        metadata
    )

    if identifier:

        filename = safe_filename(
            identifier
        )

    else:

        filename = f"metadata_{index:06d}"

    # ----------------------------------------------------
    # Distribute files into subfolders, each holding
    # at most FILES_PER_SUBDIR files.
    #
    # index is 1-based, so file 1..500 -> part_0001,
    # file 501..1000 -> part_0002, and so on.
    # ----------------------------------------------------

    subdir_number = (index - 1) // FILES_PER_SUBDIR + 1

    subdir = OUTPUT_DIR / f"part_{subdir_number:04d}"

    subdir.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = subdir / (filename + ".xml")

    # Two different identifiers can become the same file name once
    # the unsuitable characters are replaced: do not overwrite.
    if output_file.exists():

        output_file = subdir / f"{filename}_{index:06d}.xml"

    tree = ET.ElementTree(metadata)

    # Write to a temporary file and rename it: if the script is
    # interrupted while writing, no half-written .xml file remains.
    temporary_file = output_file.with_name(output_file.name + ".tmp")

    tree.write(
        temporary_file,
        encoding="utf-8",
        xml_declaration=True
    )

    os.replace(temporary_file, output_file)

    return output_file


# ============================================================
# COUNTRY SELECTION
# ============================================================

def normalise_service_url(url):
    """
    Clean the service URL read from the CSV and check that it has a
    host. Raise ValueError when it cannot be used.

    Fixed automatically:
      - spaces or quotes around the URL
      - wrong number of slashes after the scheme
        ("https:/host/..." or "https:///host/...")
      - missing scheme ("host/...", https is assumed)
    """

    url = url.strip().strip("\"'").strip()

    if not re.match(r"^https?:", url, re.IGNORECASE):

        url = "https://" + url.lstrip("/")

    url = re.sub(
        r"^(https?):/*",
        lambda match: match.group(1).lower() + "://",
        url,
        flags=re.IGNORECASE,
    )

    netloc = urlsplit(url).netloc

    if not netloc or re.search(r"\s", netloc):

        raise ValueError(f"no valid host in URL {url!r}")

    return url


def load_countries(csv_file):
    """
    Read the countries CSV and return a list of (country, url).

    The first line is the header and is skipped. Each line is split
    on the first comma only, so a service URL that contains commas
    is preserved. Empty lines and lines without a URL are ignored.
    A line whose URL is not usable is skipped with a warning.
    """

    countries = []

    # utf-8-sig removes the BOM that Excel adds when saving a CSV
    with open(csv_file, encoding="utf-8-sig") as handle:

        lines = handle.read().splitlines()

    for line in lines[1:]:

        if not line.strip():
            continue

        parts = line.split(",", 1)

        if len(parts) < 2:
            continue

        country = parts[0].strip()
        url = parts[1].strip()

        if not (country and url):
            continue

        try:

            url = normalise_service_url(url)

        except ValueError as error:

            print(f"WARNING: {country} skipped, {error}")

            continue

        countries.append((country, url))

    return countries


def strip_query_string(url):

    # The CSV URLs may already contain a query string such as
    # ?service=CSW&request=getCapabilities&version=2.0.2.
    # The requests add their own parameters, so keep only the
    # base endpoint to avoid duplicated parameters.
    parts = urlsplit(url)

    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, "", "")
    )


def select_country(countries):
    """
    Show the menu and return the chosen (country, url), or None
    when the user chooses not to download anything.
    """

    print()
    print("=" * 60)
    print("SELECT THE COUNTRY TO DOWNLOAD")
    print("=" * 60)

    for number, (country, url) in enumerate(countries, start=1):
        print(f"  {number:>2}. {country}")

    print("   0. None (exit without downloading)")
    print("-" * 60)

    while True:

        try:
            choice = input(
                "Enter the number (or the country code): "
            ).strip()

        except (EOFError, KeyboardInterrupt):
            print()
            return None

        if choice == "0":
            return None

        if choice.isdigit():

            number = int(choice)

            if 1 <= number <= len(countries):
                return countries[number - 1]

        else:

            # Also accept the country name/code typed by the user
            for country, url in countries:
                if country.lower() == choice.lower():
                    return country, url

        print(
            f"Invalid choice. Enter a number from 0 to "
            f"{len(countries)} or a country code."
        )


# ============================================================
# OUTPUT FOLDER
# ============================================================

def list_part_folders():

    if not OUTPUT_DIR.exists():
        return []

    return sorted(
        folder for folder in OUTPUT_DIR.iterdir()
        if folder.is_dir() and PART_FOLDER_PATTERN.fullmatch(folder.name)
    )


def clear_accessibility_results():
    """
    Delete the view/ and download/ folders written by
    10_accessibility.py, if they exist. They are looked for next to
    OUTPUT_DIR, and the name is compared case-insensitively.
    """

    base = OUTPUT_DIR.resolve().parent

    for entry in base.iterdir():

        if entry.is_dir() and entry.name.lower() in ACCESSIBILITY_DIRS:

            shutil.rmtree(entry)

            print(f"Folder {entry.name}/ deleted.")


def clear_previous_download():
    """
    Delete the part_XXXX folders and the progress files of a
    previous download, and the view/ and download/ folders with the
    link-check results based on it. Nothing else in OUTPUT_DIR is
    touched.
    """

    for folder in list_part_folders():
        shutil.rmtree(folder)

    for name in (STATE_FILE_NAME, JOURNAL_FILE_NAME):

        path = OUTPUT_DIR / name

        if path.exists():
            path.unlink()

    clear_accessibility_results()


def ask(question):
    """
    Read the answer of the user in lower case. Return None when
    there is no terminal (end of input) or the user presses Ctrl+C.
    """

    try:

        return input(question).strip().lower()

    except (EOFError, KeyboardInterrupt):

        print()

        return None


def prepare_output_dir(country, service_url):
    """
    Create the output folder and decide how the download starts.

    Return (ok, resume):
      ok     False when the download must not start
      resume the saved state of an interrupted download of the same
             endpoint that has to be continued, or None to start
             from the beginning

    An interrupted download of the same endpoint can be resumed.
    Anything else that is already in the folder (a completed
    download, another country) has to be deleted first, because the
    indicator scripts read every file in the folder and the records
    of the previous download would be mixed with the new ones.
    """

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    state = read_state()

    previous = list_part_folders()

    if not previous and not state:
        return True, None

    interrupted = bool(state) and not state.get("completed")

    # ------------------------------------------------------------
    # Interrupted download of the same endpoint: offer to resume
    # ------------------------------------------------------------

    if interrupted and state.get("service_url") == service_url:

        print(
            f"An interrupted download of {state.get('country') or country} "
            f"was found in {OUTPUT_DIR}"
        )
        print(
            f"  records saved so far : {state.get('saved', 0)}"
        )
        print(
            f"  last update          : {state.get('updated', 'n/a')}"
        )

        answer = ask(
            "[R]esume, [S]tart again from scratch, [C]ancel "
            "(default R): "
        )

        if answer is None or answer in ("c", "cancel"):
            return False, None

        if answer in ("", "r", "resume", "y", "yes"):
            return True, state

        if answer in ("s", "start"):

            clear_previous_download()

            print("Previous download deleted.")
            print()

            return True, None

        print("Answer not recognised.")

        return False, None

    # ------------------------------------------------------------
    # Something else is in the folder: it must be deleted
    # ------------------------------------------------------------

    files = sum(1 for folder in previous for _ in folder.glob("*.xml"))

    if interrupted:

        kind = (
            f"an interrupted download of {state.get('country', '?')} "
            f"(a different endpoint)"
        )

    else:

        kind = "a previous download"

    print(
        f"The folder {OUTPUT_DIR} already contains {kind} "
        f"({files} files in {len(previous)} subfolders)."
    )
    print(
        "If it is kept, the old records are mixed with the new ones "
        "and the indicators are wrong."
    )

    answer = ask("Delete the previous download and continue? [y/N]: ")

    if answer not in ("y", "yes"):
        return False, None

    clear_previous_download()

    print("Previous download deleted.")
    print()

    return True, None


# ============================================================
# PROGRESS (resume of an interrupted download)
# ============================================================

def _write_text_atomically(path, text):

    temporary = path.with_name(path.name + ".tmp")

    temporary.write_text(text, encoding="utf-8")

    os.replace(temporary, path)


def read_state():
    """Return the saved state of the download, or None."""

    path = OUTPUT_DIR / STATE_FILE_NAME

    if not path.exists():
        return None

    try:

        state = json.loads(path.read_text(encoding="utf-8"))

    except (OSError, ValueError):

        return None

    return state if isinstance(state, dict) else None


def write_state(state):

    state["updated"] = datetime.now().strftime("%Y-%m-%d, %H:%M:%S")

    _write_text_atomically(
        OUTPUT_DIR / STATE_FILE_NAME,
        json.dumps(state, indent=2, ensure_ascii=False),
    )


def read_journal():
    """
    Return the journal entries ({"id": ..., "file": ...}). A line
    that cannot be read (the last one, cut by the interruption) is
    ignored.
    """

    path = OUTPUT_DIR / JOURNAL_FILE_NAME

    entries = []

    if not path.exists():
        return entries

    with open(path, encoding="utf-8") as handle:

        for line in handle:

            line = line.strip()

            if not line:
                continue

            try:

                entry = json.loads(line)

            except ValueError:

                continue

            if (
                isinstance(entry, dict)
                and isinstance(entry.get("id"), str)
                and isinstance(entry.get("file"), str)
            ):
                entries.append(entry)

    return entries


def restore_progress():
    """
    Make the disk consistent with the journal before resuming.

    - journal entries whose file is missing are dropped (the record
      will be downloaded again)
    - files in the part_XXXX folders that are not in the journal are
      deleted: they are leftovers of the write that was interrupted
      (the record will be downloaded again)

    Return (entries, removed): the valid journal entries and the
    number of leftover files deleted.
    """

    entries = [
        entry for entry in read_journal()
        if (OUTPUT_DIR / entry["file"]).is_file()
    ]

    recorded = {entry["file"] for entry in entries}

    removed = 0

    for folder in list_part_folders():

        for path in folder.iterdir():

            relative = path.relative_to(OUTPUT_DIR).as_posix()

            if path.is_file() and relative not in recorded:

                path.unlink()

                removed += 1

    _write_text_atomically(
        OUTPUT_DIR / JOURNAL_FILE_NAME,
        "".join(
            json.dumps(entry, ensure_ascii=False) + "\n"
            for entry in entries
        ),
    )

    return entries, removed


# ============================================================
# DOWNLOAD RECORDS
# ============================================================

def download_records(country=None, resume=None):
    """
    Page through the GetRecords results and save every record.

    resume is the saved state of an interrupted download (see
    prepare_output_dir): the download continues from the page where
    it stopped and the records already on disk are not downloaded
    again.

    Return (fetched, saved, duplicates): records received in this
    run, records on disk (including those of the previous run) and
    records skipped because a record with the same identifier had
    already been saved.
    """

    global TYPE_NAMES

    start_position = 1

    total_records = None

    fetched = 0
    saved = 0
    duplicates = 0

    # Keys of the records already saved (identifier, or the
    # position in the result set for a record without identifier).
    seen = set()

    # Records saved by the interrupted run: when their page is
    # requested again they are skipped without being counted as
    # duplicates.
    restored = set()

    if resume:

        entries, removed = restore_progress()

        seen = {entry["id"] for entry in entries}

        restored = set(seen)

        saved = len(entries)

        start_position = int(resume.get("next_position") or 1)

        total_records = int(resume.get("total_records") or 0) or None

        if resume.get("type_names"):

            TYPE_NAMES = resume["type_names"]

        else:

            choose_type_names()

        print(
            f"Resuming from record {start_position}: "
            f"{saved} records already saved."
        )

        if removed:

            print(
                f"{removed} incomplete file(s) of the interrupted "
                f"run were deleted and will be downloaded again."
            )

        print()

    else:

        choose_type_names()

    state = {
        "country": country,
        "service_url": SERVICE_URL,
        "type_names": TYPE_NAMES,
        "total_records": total_records or 0,
        "next_position": start_position,
        "saved": saved,
        "completed": False,
        "started": (
            (resume or {}).get("started")
            or datetime.now().strftime("%Y-%m-%d, %H:%M:%S")
        ),
    }

    write_state(state)

    journal = open(
        OUTPUT_DIR / JOURNAL_FILE_NAME,
        "a" if resume else "w",
        encoding="utf-8",
    )

    try:

        fetched, saved, duplicates = _download_pages(
            state,
            journal,
            start_position,
            total_records,
            saved,
            seen,
            restored,
        )

    finally:

        journal.close()

    return fetched, saved, duplicates


def _download_pages(
    state,
    journal,
    start_position,
    total_records,
    saved,
    seen,
    restored,
):
    """
    Request the pages, save the records and keep the state and the
    journal up to date. Return (fetched, saved, duplicates).
    """

    fetched = 0
    duplicates = 0

    while True:

        xml_data = get_records(
            start_position
        )

        root = ET.fromstring(
            xml_data
        )

        # ----------------------------------------------------
        # Check CSW exception
        # ----------------------------------------------------

        exception = root.find(
            ".//ows:ExceptionText",
            NS
        )

        if exception is not None:

            raise RuntimeError(
                "CSW error: "
                + (
                    exception.text
                    or "Unknown error"
                )
            )

        # ----------------------------------------------------
        # SearchResults
        # ----------------------------------------------------

        search_results = root.find(
            ".//csw:SearchResults",
            NS
        )

        if search_results is None:

            raise RuntimeError(
                "csw:SearchResults not found "
                "in CSW response."
            )

        # ----------------------------------------------------
        # Total number of records
        # ----------------------------------------------------

        if total_records is None:

            total_records = int(
                search_results.attrib.get(
                    "numberOfRecordsMatched",
                    "0"
                ) or 0
            )

            print()
            print(
                f"Total records reported by CSW: "
                f"{total_records}"
            )
            print()

        # ----------------------------------------------------
        # Extract MD_Metadata
        # ----------------------------------------------------

        metadata_records = extract_metadata_records(
            xml_data
        )

        if not metadata_records:

            print(
                "No ISO 19139 records found "
                "in this response."
            )

            break

        # ----------------------------------------------------
        # Save records
        # ----------------------------------------------------

        saved_in_page = 0
        restored_in_page = 0

        for offset, metadata in enumerate(metadata_records):

            fetched += 1

            identifier = get_metadata_identifier(
                metadata
            )

            # A record without identifier is identified by its
            # position, which is the same if the page is requested
            # again.
            key = identifier or f"@{start_position + offset}"

            # The same record can come back on two pages when the
            # server does not keep a stable order: save it once.
            if key in seen:

                if key in restored:

                    # Saved by the interrupted run
                    restored.discard(key)

                    restored_in_page += 1

                else:

                    duplicates += 1

                continue

            seen.add(key)

            saved += 1
            saved_in_page += 1

            output_file = save_metadata(
                metadata,
                saved
            )

            # Recorded only after the file is complete on disk
            journal.write(
                json.dumps(
                    {
                        "id": key,
                        "file": output_file.relative_to(
                            OUTPUT_DIR
                        ).as_posix(),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

            journal.flush()

            print(
                f"[{saved}/{total_records or '?'}] "
                f"{identifier or output_file.name}"
            )

        # A page with only records already saved means the server
        # ignores startPosition: stop instead of looping forever.
        # (Records restored from the interrupted run do not count:
        # they are expected when the last page is requested again.)
        if saved_in_page == 0 and restored_in_page == 0:

            print(
                "The server returned only records already "
                "downloaded: stopping."
            )

            break

        # ----------------------------------------------------
        # Pagination
        # ----------------------------------------------------
        #
        # The server tells where the next page starts with the
        # nextRecord attribute (0 on the last page). It is more
        # reliable than numberOfRecordsMatched, which some servers
        # report as 0 or wrong. Without nextRecord, fall back to the
        # number of records received and to the reported total.

        next_attribute = search_results.attrib.get("nextRecord")

        last_page = False

        if next_attribute is not None and next_attribute.strip().isdigit():

            next_record = int(next_attribute)

            if next_record <= start_position:

                last_page = True

            else:

                start_position = next_record

        else:

            start_position += len(metadata_records)

            if total_records and fetched >= total_records:
                last_page = True

        # Some servers (for example the Bulgarian catalogue) do not
        # send nextRecord="0" on the last page but the position after
        # the last record (numberOfRecordsMatched + 1). Requesting it
        # makes the server answer with an error, so stop as soon as
        # the next page would start after the last record.
        if total_records and start_position > total_records:
            last_page = True

        if last_page:
            break

        # The page is complete: remember where the next one starts,
        # so that an interruption from now on resumes from here.
        state["next_position"] = start_position
        state["saved"] = saved
        state["total_records"] = total_records or 0

        write_state(state)

        time.sleep(0.2)

    # Normal end of the download (not an interruption)
    state["next_position"] = start_position
    state["saved"] = saved
    state["total_records"] = total_records or 0
    state["completed"] = True

    write_state(state)

    if total_records and saved < total_records:

        print()
        print(
            f"WARNING: the server reported {total_records} records "
            f"but {saved} were saved"
            + (f" ({duplicates} duplicates skipped)" if duplicates else "")
            + "."
        )

    return fetched, saved, duplicates


# ============================================================
# MAIN
# ============================================================

def main():

    global CSW_URL, SERVICE_URL

    # --------------------------------------------------------
    # 0. Country selection
    # --------------------------------------------------------

    if not COUNTRIES_FILE.exists():

        print(f"Countries file not found: {COUNTRIES_FILE}")

        return

    countries = load_countries(COUNTRIES_FILE)

    if not countries:

        print(f"No country found in {COUNTRIES_FILE}")

        return

    selection = select_country(countries)

    if selection is None:

        print("No country selected. Download not started.")

        return

    country, SERVICE_URL = selection

    CSW_URL = strip_query_string(SERVICE_URL)

    print()
    print(f"Country  : {country}")
    print(f"Endpoint : {CSW_URL}")
    print()

    ok, resume = prepare_output_dir(country, SERVICE_URL)

    if not ok:

        print("Download not started.")

        return

    # --------------------------------------------------------
    # 1. GetCapabilities
    # --------------------------------------------------------

    try:

        capabilities = get_capabilities()

    except requests.exceptions.RequestException as error:

        print()
        print(f"ERROR: cannot read the capabilities of {CSW_URL}")
        print(f"  {error}")

        return

    # Save capabilities for reference
    capabilities_file = OUTPUT_DIR / "GetCapabilities.xml"

    capabilities_file.write_bytes(
        capabilities
    )

    print(
        f"Capabilities saved to: "
        f"{capabilities_file}"
    )

    # --------------------------------------------------------
    # 2. Check ISO 19139 support
    # --------------------------------------------------------

    iso_supported = check_iso19139_support(
        capabilities
    )

    if not iso_supported:

        print()
        print(
            "The server does not appear to advertise "
            "ISO 19139 output."
        )

        print(
            "The script will stop rather than download "
            "CSW Dublin Core records."
        )

        return

    # --------------------------------------------------------
    # 3. Download records
    # --------------------------------------------------------

    resume_hint = (
        "Run the script again and choose \"Resume\" to continue "
        "from where it stopped."
    )

    try:

        fetched, downloaded, duplicates = download_records(
            country,
            resume,
        )

    except KeyboardInterrupt:

        print()
        print("Download interrupted by the user.")
        print(f"{SUMMARY_FILE} was not updated. {resume_hint}")

        return

    except (
        requests.exceptions.RequestException,
        ET.ParseError,
        RuntimeError,
    ) as error:

        print()
        print(f"ERROR: download interrupted: {error}")
        print(f"{SUMMARY_FILE} was not updated. {resume_hint}")

        return

    # --------------------------------------------------------
    # DONE
    # --------------------------------------------------------

    print()
    print("=" * 60)
    print("DOWNLOAD COMPLETED")
    print("=" * 60)
    print(
        f"Metadata downloaded : {downloaded}"
    )

    if duplicates:

        print(
            f"Duplicates skipped   : {duplicates}"
        )

    print(
        f"Output directory     : {OUTPUT_DIR}"
    )
    print("=" * 60)

    # --------------------------------------------------------
    # UPDATE SUMMARY WORKBOOK (endpoint URL + harvest date)
    # --------------------------------------------------------

    harvest_timestamp = datetime.now().strftime(
        "%Y-%m-%d, %H:%M:%S"
    )

    if SUMMARY_FILE.exists():

        update_cells(
            SUMMARY_FILE,
            {
                SUMMARY_ENDPOINT_CELL: SERVICE_URL,
                SUMMARY_DATE_CELL: harvest_timestamp,
            },
        )

        print()
        print(
            f"Updated {SUMMARY_FILE}:"
        )
        print(
            f"  {SUMMARY_ENDPOINT_CELL} (Endpoint URL)       "
            f"= {SERVICE_URL}"
        )
        print(
            f"  {SUMMARY_DATE_CELL} (Harvest date/time)   "
            f"= {harvest_timestamp}"
        )

    else:

        print()
        print(
            f"WARNING: {SUMMARY_FILE} not found, "
            "endpoint URL and harvest date were not written."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()

