"""
Minimal helper to update specific cells in summary.xlsx using only
the Python standard library (no openpyxl / pandas required).

An .xlsx file is a ZIP archive containing XML parts. This module
updates the inline value of individual cells in the first worksheet
while leaving every other part (styles, theme, other cells) intact.

It only supports the simple layout used by summary.xlsx, where each
cell stores its value inline as:

    <c r="B7" t="str"><v>1332</v></c>

or, for numeric cells:

    <c r="B45"><v>1313</v></c>
"""

import re
import shutil
import tempfile
import zipfile
from pathlib import Path


SHEET_PART = "xl/worksheets/sheet1.xml"


def _build_cell_xml(cell_ref, value):

    # None or "" means "no value": the cell is written empty, without
    # any content, so it is really blank in Excel (e.g. an NSi4.x
    # indicator when there is no service of that type).
    if value is None or str(value) == "":
        return f'<c r="{cell_ref}"/>'

    # Store the value as text (t="str") so it works for both the
    # URL/date strings and the numeric indicator counts. The sheet
    # already marks these cells as "number stored as text" via
    # <ignoredErrors>, so this matches the existing behaviour.

    escaped = (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    return (
        f'<c r="{cell_ref}" t="str"><v>{escaped}</v></c>'
    )


def _replace_cell(sheet_xml, cell_ref, value):

    new_cell = _build_cell_xml(cell_ref, value)

    # Match an existing cell, whether it is self-closing
    # (<c r="B7"/>) or has content (<c r="B7" ...>...</c>).
    pattern = re.compile(
        r'<c r="' + re.escape(cell_ref) + r'"(?:[^>]*?/>|[^>]*?>.*?</c>)',
        re.DOTALL,
    )

    new_xml, count = pattern.subn(new_cell, sheet_xml, count=1)

    if count == 1:
        return new_xml

    # The cell does not exist yet: insert it into the right row,
    # or create the row if it is missing as well.
    return _insert_cell(sheet_xml, cell_ref, new_cell)


def _split_ref(cell_ref):

    match = re.match(r"([A-Z]+)(\d+)", cell_ref)

    if not match:
        raise ValueError(f"Invalid cell reference: {cell_ref}")

    column = match.group(1)
    row = int(match.group(2))

    return column, row


def _insert_cell(sheet_xml, cell_ref, new_cell):

    column, row = _split_ref(cell_ref)

    row_pattern = re.compile(
        r'(<row r="' + str(row) + r'"[^>]*>)(.*?)(</row>)',
        re.DOTALL,
    )

    match = row_pattern.search(sheet_xml)

    if match:
        # Append the new cell at the end of the existing row.
        # Ordering within the row is not strictly required by the
        # consumers here, but we keep it simple and append.
        updated_row = match.group(1) + match.group(2) + new_cell + match.group(3)
        return sheet_xml[:match.start()] + updated_row + sheet_xml[match.end():]

    # Row missing entirely: add it right before </sheetData>.
    new_row = f'<row r="{row}">{new_cell}</row>'

    return sheet_xml.replace(
        "</sheetData>",
        new_row + "</sheetData>",
        1,
    )


def update_cells(xlsx_path, updates):
    """
    Update one or more cells in the first worksheet of an xlsx file.

    xlsx_path : path to the .xlsx file
    updates   : dict mapping a cell reference (e.g. "B7") to its new
                value (str or number)

    The file is rewritten atomically: a temporary copy is produced
    and then moved over the original, so a failure midway does not
    corrupt the existing file.
    """

    xlsx_path = Path(xlsx_path)

    if not xlsx_path.exists():
        raise FileNotFoundError(f"Excel file not found: {xlsx_path}")

    with zipfile.ZipFile(xlsx_path, "r") as zin:

        names = zin.namelist()

        if SHEET_PART not in names:
            raise RuntimeError(
                f"{SHEET_PART} not found inside {xlsx_path.name}"
            )

        sheet_xml = zin.read(SHEET_PART).decode("utf-8")

        for cell_ref, value in updates.items():
            sheet_xml = _replace_cell(sheet_xml, cell_ref, value)

        # Write every part back into a new archive, replacing only
        # the worksheet content.
        tmp_fd, tmp_name = tempfile.mkstemp(
            suffix=".xlsx",
            dir=str(xlsx_path.parent),
        )

        import os
        os.close(tmp_fd)

        with zipfile.ZipFile(tmp_name, "w", zipfile.ZIP_DEFLATED) as zout:

            for item in zin.infolist():

                if item.filename == SHEET_PART:
                    zout.writestr(item, sheet_xml.encode("utf-8"))
                else:
                    zout.writestr(item, zin.read(item.filename))

    shutil.move(tmp_name, xlsx_path)

