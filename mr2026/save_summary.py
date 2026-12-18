"""
Save a copy of summary.xlsx named after the analysed country.

The country is read from metadata/download_state.json, written by
0_download_csw_iso19139.py. For example, after an analysis of Italy
summary.xlsx is copied to results/IT.xlsx and the worksheet inside the
copy is renamed "IT".

summary.xlsx is copied, not renamed: it is the template every script
of calculate.sh writes into, so it has to stay in place for the next
run. summary.xlsx itself is never modified.

The copy is made only when the metadata download is complete. With
an interrupted download the indicators refer to part of the records
only, so no country file is produced.

Only the Python standard library is used: the .xlsx is a ZIP archive
and only the parts holding the sheet name are changed, every other
part is copied untouched.

Usage:
    python save_summary.py
"""

import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


# ============================================================
# CONFIGURATION
# ============================================================

SUMMARY_FILE = Path("summary.xlsx")

# Folder receiving the country files (created if missing). The country
# dashboard of generate_dashboard.py is saved in the same folder, so its
# "Download" link (IT.xlsx) points to this file.
RESULTS_DIR = Path("results")

# Progress file of 0_download_csw_iso19139.py (holds the country).
STATE_FILE = Path("metadata") / "download_state.json"

# Characters that cannot be used in a file name.
UNSAFE_CHARACTERS = re.compile(r'[<>:"/\\|?*\s]')

# Characters that Excel does not allow in a sheet name, and its
# maximum length.
SHEET_UNSAFE_CHARACTERS = re.compile(r"[\[\]:*?/\\]")
SHEET_NAME_MAX_LENGTH = 31

# Parts of the .xlsx package that hold the sheet name.
WORKBOOK_PART = "xl/workbook.xml"
APP_PART = "docProps/app.xml"


# ============================================================
# HELPERS
# ============================================================

def read_state():

    try:

        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))

    except (OSError, ValueError):

        return None

    return state if isinstance(state, dict) else None


def sheet_name_for(country):
    """Return a valid Excel sheet name for the country code."""

    name = SHEET_UNSAFE_CHARACTERS.sub("_", country).strip("'")

    return name[:SHEET_NAME_MAX_LENGTH] or "Sheet1"


def rename_first_sheet(workbook_xml, app_xml, new_name):
    """
    Rename the first worksheet.

    workbook.xml holds the real name (<sheet name="..."/>);
    docProps/app.xml repeats it in the list of the document parts
    (TitlesOfParts), which is updated too so that the file
    properties match. Return (workbook_xml, app_xml, old_name).
    """

    match = re.search(r'<sheet\b[^>]*?\bname="([^"]*)"', workbook_xml)

    if not match:
        raise KeyError("no <sheet> element in xl/workbook.xml")

    old_name = match.group(1)

    new_attr = escape(new_name, {'"': "&quot;"})

    workbook_xml = (
        workbook_xml[:match.start(1)]
        + new_attr
        + workbook_xml[match.end(1):]
    )

    # Sheet-qualified references in defined names (print areas,
    # named ranges): 'COUNTRY'!$A$1 or COUNTRY!$A$1.
    for old_ref in (f"'{old_name}'!", f"{old_name}!"):
        workbook_xml = workbook_xml.replace(old_ref, f"'{new_attr}'!")

    if app_xml is not None:

        app_xml = app_xml.replace(
            f"<vt:lpstr>{old_name}</vt:lpstr>",
            f"<vt:lpstr>{escape(new_name)}</vt:lpstr>",
            1,
        )

    return workbook_xml, app_xml, old_name


def write_country_copy(source, target, sheet_name):
    """
    Write target as a copy of source with the first worksheet
    renamed to sheet_name. The file is written to a temporary file
    first and then moved over target, so a failure never leaves a
    half-written workbook. Return the old sheet name.
    """

    tmp_path = None

    try:

        with zipfile.ZipFile(source, "r") as zin:

            names = zin.namelist()

            workbook_xml = zin.read(WORKBOOK_PART).decode("utf-8")

            app_xml = (
                zin.read(APP_PART).decode("utf-8")
                if APP_PART in names else None
            )

            workbook_xml, app_xml, old_name = rename_first_sheet(
                workbook_xml, app_xml, sheet_name
            )

            fd, tmp_path = tempfile.mkstemp(
                suffix=".xlsx",
                dir=str(target.resolve().parent),
            )

            os.close(fd)

            with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:

                for item in zin.infolist():

                    if item.filename == WORKBOOK_PART:
                        data = workbook_xml.encode("utf-8")
                    elif item.filename == APP_PART:
                        data = app_xml.encode("utf-8")
                    else:
                        data = zin.read(item.filename)

                    zout.writestr(item, data)

        os.replace(tmp_path, target)

        tmp_path = None

        return old_name

    finally:

        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


# ============================================================
# MAIN
# ============================================================

def main():

    if not SUMMARY_FILE.exists():

        print(f"WARNING: {SUMMARY_FILE} not found, nothing to save.")

        return 1

    state = read_state()

    if state is None:

        print(
            f"WARNING: {STATE_FILE} not found or unreadable, "
            "the analysed country is unknown. Country file not created."
        )

        return 1

    country = UNSAFE_CHARACTERS.sub("_", str(state.get("country") or "").strip())

    if not country:

        print("WARNING: no country in the download state. Country file not created.")

        return 1

    if not state.get("completed"):

        print(
            f"WARNING: the metadata download of {country} is not complete, "
            "the indicators are partial. Country file not created."
        )

        return 1

    target = RESULTS_DIR / f"{country}{SUMMARY_FILE.suffix}"

    sheet_name = sheet_name_for(country)

    try:

        RESULTS_DIR.mkdir(parents=True, exist_ok=True)

        old_name = write_country_copy(SUMMARY_FILE, target, sheet_name)

    except (OSError, KeyError, zipfile.BadZipFile) as error:

        print(
            f"WARNING: cannot write {target} (is it open in Excel?): {error}"
        )

        return 1

    print(f"Results of {country} saved to: {target}")
    print(f"  worksheet renamed: {old_name} -> {sheet_name}")

    return 0


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    sys.exit(main())
