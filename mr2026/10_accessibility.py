"""
INSPIRE M&R Link Checker - metadata folder variant
==================================================

This script reproduces the behaviour of the existing link-checker pipeline
(view.py / download.py -> view_url.py / download_url.py -> view_download.py)
but takes as input a folder of ISO 19139 XML metadata records instead of the
per-country CSV files found in the `input` folder.

Expected input layout
----------------------
A `metadata` folder containing the XML records, optionally split into
sub-folders of (typically) 500 records each, e.g.:

    metadata/
        000/
            record_0001.xml
            record_0002.xml
            ...
        001/
            ...

The folder is scanned recursively, so any nesting depth is supported.

What it does
------------
1. Parses every *.xml record (ISO 19139 / gmd) found under `metadata`, but
   only the records that describe a spatial DATA SET are analysed: those
   whose gmd:hierarchyLevel/gmd:MD_ScopeCode/@codeListValue is "dataset" or
   "series", the same population counted by indicator DSi1.1
   (1_calculate_DSi1.1.py). Service records, records of any other type,
   records without a scope code and GetCapabilities.xml are skipped: their
   URLs are not extracted and they are not part of any denominator.
   - The record UUID is taken from gmd:fileIdentifier, falling back to the
     file name (without extension) when no fileIdentifier is present.
   - View service URLs (WMS, WMTS) and download service URLs
     (WFS, Atom, WCS, SOS, OGC API - Features, OGC SensorThings API) are
     extracted from every gmd:URL element, exactly as in view.py / download.py.
2. Writes the extracted URL lists to:
        view/View_metadata.csv
        download/Download_metadata.csv
3. Checks whether each extracted URL is reachable within the required time
   limit (5s for view services, 10s for download services), reproducing the
   fallback logic of view_url.py and download_url.py. Results are written to:
        view/View_metadata_url_check_results.csv
        view/View_metadata_failed_requests.log
        download/Download_metadata_url_check_results.csv
        download/Download_metadata_failed_requests.log
4. Determines, for every UUID, whether both a valid view URL and a valid
   download URL were found, and writes the aggregated result to:
        summary.csv

5. Writes the accessibility percentages into the Excel file `summary.xlsx`
   (first sheet), rounded half-up to the nearest integer:
        B25 = valid view UUIDs / unique UUIDs processed in the view check
        B26 = valid download UUIDs / unique UUIDs processed in the download check
        B24 = UUIDs with both valid view and download / total unique DATA SET
              records (including those without view/download URLs)
   B25 is written as soon as the view check ends, B26 and B24 once the
   download check ends. If the Excel file cannot be found or written (e.g. it
   is open in Excel) a warning is printed and the run continues.

Run from the `link-checker_script` folder:
    python metadata_link_checker.py
Optionally pass a different metadata folder path and/or the path of summary.xlsx:
    python metadata_link_checker.py path/to/metadata
    python metadata_link_checker.py path/to/metadata path/to/summary.xlsx
"""

import os
import sys
import csv
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from xml.sax.saxutils import escape

import requests
from lxml import etree

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Optional flag: --fresh ignores any previous partial results and starts over.
FORCE_FRESH = '--fresh' in sys.argv[1:]
_args = [a for a in sys.argv[1:] if a != '--fresh']

# Input folder holding the ISO 19139 XML records (recursively scanned).
metadata_dir = _args[0] if len(_args) > 0 else 'metadata'

# Marker file created when a run completes. If it exists at startup, the
# previous run was complete, so a new run starts from scratch; if it does not
# exist, the previous run was interrupted and the partial results are reused.
complete_marker = '.accessibility_complete'

# Output folders / files (kept consistent with the existing pipeline).
view_dir = 'view'
download_dir = 'download'

view_extract_csv = os.path.join(view_dir, 'View_metadata.csv')
download_extract_csv = os.path.join(download_dir, 'Download_metadata.csv')

view_results_csv = os.path.join(view_dir, 'View_metadata_url_check_results.csv')
view_failed_log = os.path.join(view_dir, 'View_metadata_failed_requests.log')

download_results_csv = os.path.join(download_dir, 'Download_metadata_url_check_results.csv')
download_failed_log = os.path.join(download_dir, 'Download_metadata_failed_requests.log')

summary_csv = 'summary.csv'

# Excel file receiving the percentages, and the cells to fill.
summary_xlsx = _args[1] if len(_args) > 1 else 'summary.xlsx'
CELL_BOTH = 'B24'      # valid view AND download / total data set records
CELL_VIEW = 'B25'      # valid view / UUIDs processed in the view check
CELL_DOWNLOAD = 'B26'  # valid download / UUIDs processed in the download check

# Label used in the summary file (equivalent to the "country" column in the
# original view_download.py). It is derived from the metadata folder name.
dataset_label = os.path.basename(os.path.normpath(metadata_dir)) or 'metadata'

# XML namespaces used by ISO 19139 records.
NAMESPACES = {
    "gmd": "http://www.isotc211.org/2005/gmd",
    "gco": "http://www.isotc211.org/2005/gco",
}

# Resource types (gmd:MD_ScopeCode/@codeListValue) analysed by this script.
# Same set as DATASET_SCOPE_CODES in 1_calculate_DSi1.1.py (indicator
# DSi1.1): a single dataset and a dataset series. Remove "series" here to
# analyse plain "dataset" records only.
DATASET_SCOPE_CODES = {"dataset", "series"}

# Capabilities document saved by 0_download_csw_iso19139.py: not a record.
CAPABILITIES_FILE_NAME = "getcapabilities.xml"

# Regex patterns identifying view / download service URLs (same as the
# original view.py and download.py scripts).
view_url_pattern = re.compile(r'https?://.*?(WMS|wms|WMTS|wmts).*', re.IGNORECASE)
download_url_pattern = re.compile(
    r'https?://.*?(WFS|wfs|atom|ATOM|WCS|wcs|SOS|sos|API Features|SensorThings).*',
    re.IGNORECASE,
)

# Request timeouts (seconds): 5s for view services, 10s for download services.
view_timeout = 5
download_timeout = 10

# Allow very large CSV fields (mirrors the original scripts).
csv.field_size_limit(sys.maxsize if sys.maxsize < 2**31 else 2**31 - 1)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def iter_xml_files(root_dir):
    """Yield every *.xml file under root_dir, recursing into sub-folders."""
    for dirpath, _dirnames, filenames in os.walk(root_dir):
        for name in sorted(filenames):
            if name.lower().endswith('.xml'):
                yield os.path.join(dirpath, name)


def parse_record(xml_path):
    """Parse a single ISO 19139 record.

    Returns a tuple (uuid, scope, view_urls, download_urls), where scope is
    the resource type (gmd:MD_ScopeCode/@codeListValue, e.g. "dataset"), or
    None when it is missing. On parse error, returns (uuid, None, [], []) and
    prints a warning so the whole run is not aborted.
    """
    # Fallback UUID: file name without extension.
    fallback_uuid = os.path.splitext(os.path.basename(xml_path))[0]

    try:
        # Use a tolerant parser and let lxml handle the XML declaration /
        # encoding by reading raw bytes.
        with open(xml_path, 'rb') as fh:
            content = fh.read()
        root = etree.fromstring(content)
    except (etree.XMLSyntaxError, OSError) as exc:
        print(f"WARNING: could not parse {xml_path}: {exc}")
        return fallback_uuid, None, [], []

    # Resource type, read like 1_calculate_DSi1.1.py: the first
    # gmd:hierarchyLevel/gmd:MD_ScopeCode element, attribute codeListValue.
    scope = None
    scope_values = root.xpath(
        "(//gmd:hierarchyLevel/gmd:MD_ScopeCode)[1]/@codeListValue",
        namespaces=NAMESPACES,
    )
    if scope_values and scope_values[0].strip():
        scope = scope_values[0].strip()

    # Extract the fileIdentifier as the UUID when available.
    uuid = fallback_uuid
    id_elements = root.xpath(
        "//gmd:fileIdentifier/gco:CharacterString/text()", namespaces=NAMESPACES
    )
    if id_elements and id_elements[0].strip():
        uuid = id_elements[0].strip()

    # Extract all URLs and classify them.
    url_elements = root.xpath("//gmd:URL/text()", namespaces=NAMESPACES)
    view_urls = []
    download_urls = []
    for url in url_elements:
        url = url.strip()
        if not url:
            continue
        if view_url_pattern.search(url):
            view_urls.append(url)
        if download_url_pattern.search(url):
            download_urls.append(url)

    return uuid, scope, view_urls, download_urls


def check_url(url, timeout, get_fallback_statuses=None):
    """Check whether a URL is reachable.

    Mirrors the logic of the original *_url.py scripts:
      - A HEAD request returning 200 is a success.
      - If get_fallback_statuses is None (view behaviour), any non-200 HEAD
        triggers a GET fallback.
      - If get_fallback_statuses is a set (download behaviour), only those
        HEAD status codes trigger a GET fallback; other non-200 codes fail.

    Returns (success: bool, error_message: str | None).
    """
    try:
        response = requests.head(url, timeout=timeout, allow_redirects=True)
        if response.status_code == 200:
            return True, None

        if get_fallback_statuses is None or response.status_code in get_fallback_statuses:
            response = requests.get(url, timeout=timeout)
            if response.status_code == 200:
                return True, None
            return False, f"URL responded with status code: {response.status_code}"

        return False, f"URL responded with status code: {response.status_code}"
    except requests.exceptions.RequestException as exc:
        return False, str(exc)


def write_extracted_csv(path, rows):
    """Write the extracted (uuid, url) pairs to a CSV file."""
    with open(path, mode='w', newline='', encoding='utf-8') as outfile:
        writer = csv.DictWriter(outfile, fieldnames=['uuid', 'data'])
        writer.writeheader()
        for uuid, url in rows:
            writer.writerow({'uuid': uuid, 'data': url})


RESULT_FIELDS = ['uuid', 'url', 'url_status', 'timestamp']


def load_previous_successes(results_csv):
    """Read the successful rows of a (possibly partial) results CSV.

    Only successes (url_status 1) are reused on resume. Failures are NOT
    kept: an interruption is often caused by a network outage, and every URL
    checked during the outage would otherwise stay marked as failed forever,
    lowering the percentages compared with an uninterrupted run. Failed URLs
    are therefore checked again. Malformed rows (e.g. a line truncated by a
    crash) are ignored as well.

    Returns the list of valid successful rows.
    """
    if not os.path.isfile(results_csv):
        return []

    kept = []
    with open(results_csv, mode='r', newline='', encoding='utf-8') as infile:
        for row in csv.DictReader(infile):
            if (row.get('uuid') and row.get('url') and row.get('timestamp')
                    and row.get('url_status') == '1'):
                kept.append({k: row[k] for k in RESULT_FIELDS})
    return kept


def check_extracted(rows, results_csv, failed_log, timeout, get_fallback_statuses, resume=True):
    """Run the reachability check over extracted (uuid, url) rows.

    Reproduces the behaviour of view_url.py / download_url.py:
      - For each UUID, once one URL responds successfully the remaining URLs
        of that UUID are skipped.
    Writes the per-URL results CSV and the failed-requests log.
    Returns the set of UUIDs that have at least one reachable URL.

    When resume is True and a results CSV from an interrupted run exists, the
    URLs already checked are not requested again and new results are appended.
    """
    all_uuids = set()

    # Reuse only successes that belong to the URLs of the current run: a
    # partial file from an older run could contain URLs of records that are
    # no longer analysed (e.g. service records) and would inflate the counts.
    current_pairs = set(rows)
    kept = [
        r for r in (load_previous_successes(results_csv) if resume else [])
        if (r['uuid'], r['url']) in current_pairs
    ]
    done_pairs = {(r['uuid'], r['url']) for r in kept}
    successful_uuids = {r['uuid'] for r in kept}
    if kept:
        print(f"Resuming: {len(kept)} successful URL(s) reused from {results_csv}; "
              f"previously failed URLs will be checked again.")

    # The results file is rewritten with only the reused successes, then new
    # results are appended. The failed-requests log is always rewritten,
    # since every failure is re-checked and logged again if it still fails.
    with open(results_csv, mode='w', newline='', encoding='utf-8') as outfile, \
            open(failed_log, mode='w', newline='', encoding='utf-8') as log_file:

        writer = csv.DictWriter(outfile, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(kept)
        outfile.flush()

        total_urls = len(rows)
        for index, (uuid, url) in enumerate(rows, start=1):
            all_uuids.add(uuid)

            # Progress indicator: how many URLs have been processed so far.
            progress = f"[{index}/{total_urls}]"

            # Already checked in a previous (interrupted) run.
            if (uuid, url) in done_pairs:
                continue

            # Skip further URLs for a UUID that already has a success.
            if uuid in successful_uuids:
                print(f"{progress} UUID {uuid}: URL {url} skipped (UUID already reachable)")
                continue

            url_status, error_message = check_url(url, timeout, get_fallback_statuses)
            timestamp = datetime.now().isoformat()

            if url_status:
                successful_uuids.add(uuid)
            else:
                log_file.write(
                    f"{timestamp}: UUID {uuid}: URL {url} failed - {error_message}\n"
                )
                log_file.flush()

            writer.writerow({
                'uuid': uuid,
                'url': url,
                'url_status': int(url_status),
                'timestamp': timestamp,
            })
            # Flush every result to disk so an interruption loses nothing.
            outfile.flush()

            print(
                f"{progress} {timestamp}: UUID {uuid}: URL {url} "
                f"responded with status {int(url_status)}"
            )

    failure_count = len(all_uuids - successful_uuids)
    print(f"Finished checking URLs. Results written to: {results_csv}")
    print(f"Failed requests logged to: {failed_log}")
    print(f"Total unique UUIDs processed: {len(all_uuids)}")
    print(f"{len(successful_uuids)} UUID(s) with at least one successful response")
    print(f"{failure_count} UUID(s) without any successful response")
    print(
        f"Success rate: {len(successful_uuids)}/{len(all_uuids)} = "
        f"{percentage(len(successful_uuids), len(all_uuids))}%"
    )

    return successful_uuids, all_uuids


def percentage(part, total):
    """Return part/total as a percentage, rounded half-up to an integer.

    Python's built-in round() uses banker's rounding (e.g. 0.5 -> 0), so
    Decimal with ROUND_HALF_UP is used to get the usual mathematical rounding.
    Returns 0 when total is 0.
    """
    if not total:
        return 0
    value = Decimal(part) * 100 / Decimal(total)
    return int(value.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def update_summary_xlsx(cell, value):
    """Write an integer value into `cell` of the first sheet of summary.xlsx.

    The .xlsx is a zip package: only the cell element in the first worksheet
    XML is changed, every other part is copied untouched. The cell keeps the
    text type (t="str") used by the other values of the sheet. Errors (file
    missing, file locked by Excel, cell not found) only produce a warning so
    that a long run is never aborted at the end.
    """
    if not os.path.isfile(summary_xlsx):
        print(f"WARNING: '{summary_xlsx}' not found; {cell} = {value}% not written.")
        return

    sheet_name = 'xl/worksheets/sheet1.xml'
    cell_re = re.compile(r'<c r="%s"(?:\s[^>]*)?(?:/>|>.*?</c>)' % cell, re.DOTALL)
    new_cell = f'<c r="{cell}" t="str"><v>{escape(str(value))}</v></c>'

    tmp_path = None
    try:
        with zipfile.ZipFile(summary_xlsx, 'r') as zin:
            sheet_xml = zin.read(sheet_name).decode('utf-8')
            if not cell_re.search(sheet_xml):
                print(f"WARNING: cell {cell} not found in '{summary_xlsx}'; value not written.")
                return
            sheet_xml = cell_re.sub(lambda _m: new_cell, sheet_xml, count=1)

            fd, tmp_path = tempfile.mkstemp(suffix='.xlsx', dir=os.path.dirname(os.path.abspath(summary_xlsx)))
            os.close(fd)
            with zipfile.ZipFile(tmp_path, 'w', zipfile.ZIP_DEFLATED) as zout:
                for item in zin.infolist():
                    data = sheet_xml.encode('utf-8') if item.filename == sheet_name else zin.read(item.filename)
                    zout.writestr(item, data)

        shutil.move(tmp_path, summary_xlsx)
        tmp_path = None
        print(f"Excel updated: {summary_xlsx} {cell} = {value}")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        print(f"WARNING: could not update {cell} in '{summary_xlsx}' "
              f"(is it open in Excel?): {exc}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


def write_summary(valid_view_uuids, valid_download_uuids, phase):
    """Write/update summary.csv with the current figures.

    Called twice: first right after the view check (download set still empty),
    then after the download check with the complete picture. The 'Common UUIDs
    with url_status 1' column keeps the same meaning as the original
    view_download.py (UUIDs that have BOTH a valid view and a valid download
    URL); the extra columns expose the partial state so the progressively
    updated file is meaningful on its own.
    """
    common_uuids = valid_view_uuids & valid_download_uuids

    with open(summary_csv, mode='w', newline='', encoding='utf-8') as summary_file:
        writer = csv.writer(summary_file)
        writer.writerow([
            'Country',
            'Common UUIDs with url_status 1',
            'Valid view UUIDs',
            'Valid download UUIDs',
        ])
        writer.writerow([
            dataset_label,
            len(common_uuids),
            len(valid_view_uuids),
            len(valid_download_uuids),
        ])

    print(f"\nSummary updated ({phase}) -> {summary_csv}")
    print(
        f"{dataset_label}: valid view {len(valid_view_uuids)}, "
        f"valid download {len(valid_download_uuids)}, "
        f"both valid {len(common_uuids)}."
    )


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def main():
    if not os.path.isdir(metadata_dir):
        sys.exit(
            f"ERROR: metadata folder '{metadata_dir}' not found. "
            f"Provide a valid path (optionally as a command-line argument)."
        )

    os.makedirs(view_dir, exist_ok=True)
    os.makedirs(download_dir, exist_ok=True)

    # Decide between resuming an interrupted run and starting over.
    if os.path.exists(complete_marker):
        os.remove(complete_marker)  # previous run finished: start a new one
        resume = False
    else:
        resume = not FORCE_FRESH
    if FORCE_FRESH:
        print("--fresh requested: previous partial results ignored.")
    elif resume and (os.path.isfile(view_results_csv) or os.path.isfile(download_results_csv)):
        print("Previous interrupted run detected: resuming from saved results.")

    # Step 1 - extract URLs from the data set records (dataset / series).
    view_rows = []       # list of (uuid, url)
    download_rows = []    # list of (uuid, url)
    record_count = 0      # records found (GetCapabilities.xml excluded)
    dataset_count = 0     # records analysed (data sets)
    skipped_by_scope = {}  # scope code (or None) -> number of skipped records
    record_uuids = set()  # unique UUIDs of the analysed (data set) records

    for xml_path in iter_xml_files(metadata_dir):
        # The capabilities document is not a metadata record.
        if os.path.basename(xml_path).lower() == CAPABILITIES_FILE_NAME:
            continue

        record_count += 1
        uuid, scope, view_urls, download_urls = parse_record(xml_path)

        # Only data sets are analysed (same population as DSi1.1).
        if scope not in DATASET_SCOPE_CODES:
            skipped_by_scope[scope] = skipped_by_scope.get(scope, 0) + 1
            continue

        dataset_count += 1
        record_uuids.add(uuid)

        for url in view_urls:
            view_rows.append((uuid, url))
        for url in download_urls:
            download_rows.append((uuid, url))

        print(
            f"Parsed {xml_path} -> UUID {uuid} ({scope}): "
            f"{len(view_urls)} view URL(s), {len(download_urls)} download URL(s)"
        )

    if record_count == 0:
        sys.exit(f"ERROR: no XML records found under '{metadata_dir}'.")

    skipped_total = sum(skipped_by_scope.values())
    print(f"\nFound {record_count} XML record(s): {dataset_count} data set record(s) "
          f"analysed, {skipped_total} skipped (not a data set).")
    for scope, count in sorted(skipped_by_scope.items(), key=lambda item: str(item[0])):
        print(f"  skipped {scope if scope else 'missing/invalid scope code'}: {count}")
    if dataset_count == 0:
        sys.exit(
            "ERROR: no data set records (scope code "
            f"{'/'.join(sorted(DATASET_SCOPE_CODES))}) found under '{metadata_dir}'."
        )
    print(f"Extracted {len(view_rows)} view URL(s) and {len(download_rows)} download URL(s).\n")

    # Step 2 - persist the extracted lists (same format as View_MS / Download_MS).
    write_extracted_csv(view_extract_csv, view_rows)
    write_extracted_csv(download_extract_csv, download_rows)
    print(f"View URLs written to: {view_extract_csv}")
    print(f"Download URLs written to: {download_extract_csv}\n")

    # Step 3 - reachability checks, writing/updating summary.csv after each phase.

    # 3a - view services. The download phase has not run yet, so no UUID can
    # yet qualify as having BOTH valid URLs: 'valid download' and 'both' are 0.
    print("Checking view service URLs...")
    valid_view_uuids, all_view_uuids = check_extracted(
        view_rows, view_results_csv, view_failed_log,
        timeout=view_timeout, get_fallback_statuses=None, resume=resume,
    )
    write_summary(valid_view_uuids, set(), phase='after view check')
    update_summary_xlsx(CELL_VIEW, percentage(len(valid_view_uuids), len(all_view_uuids)))

    # 3b - download services. Now the full picture is available and the
    # summary is updated with the final figures.
    print("\nChecking download service URLs...")
    valid_download_uuids, all_download_uuids = check_extracted(
        download_rows, download_results_csv, download_failed_log,
        timeout=download_timeout, get_fallback_statuses={405, 501}, resume=resume,
    )
    write_summary(valid_view_uuids, valid_download_uuids, phase='after download check')
    update_summary_xlsx(
        CELL_DOWNLOAD, percentage(len(valid_download_uuids), len(all_download_uuids))
    )

    # Both: UUIDs valid for view AND download, over the total number of unique
    # data set records (including records with no view/download URL).
    both_count = len(valid_view_uuids & valid_download_uuids)
    both_pct = percentage(both_count, len(record_uuids))
    print(
        f"\nView + download success rate: {both_count}/{len(record_uuids)} "
        f"data sets = {both_pct}%"
    )
    update_summary_xlsx(CELL_BOTH, both_pct)

    # Mark the run as complete: the next run will start from scratch.
    with open(complete_marker, 'w', encoding='utf-8') as marker:
        marker.write(datetime.now().isoformat())


if __name__ == '__main__':
    main()

