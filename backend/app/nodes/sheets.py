"""sheets.upsert_row: write one row keyed by a value in a key column. Same key again updates the row in place."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

from app.engine.errors import StepError
from app.nodes.google_http import call

BASE = "https://sheets.googleapis.com/v4/spreadsheets"
RANGE_RE = re.compile(r"^(?:(?P<sheet>'(?:[^']|'')+'|[^!']+)!)?(?P<c1>[A-Z]{1,3}):(?P<c2>[A-Z]{1,3})$")


def col_to_num(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch) - 64)
    return n


def num_to_col(n: int) -> str:
    out = ""
    while n:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def _a1(sheet: str | None, a: str) -> str:
    return f"{sheet}!{a}" if sheet else a


def upsert_row(http: httpx.Client, token: str, params: dict[str, Any]) -> dict:
    sid = params["spreadsheet_id"]
    m = RANGE_RE.match(params["range"])
    if not m:
        raise StepError("sheets.bad_range", "permanent", "Use column letters only, like Tracker!A:G")
    sheet, c1, c2 = m.group("sheet"), m.group("c1"), m.group("c2")
    key_col = str(params["key_column"]).upper()
    key = str(params["key"])
    values = ["" if v is None else v for v in params["values"]]
    n1, n2, nk = col_to_num(c1), col_to_num(c2), col_to_num(key_col)
    if not (n1 <= nk <= n2):
        raise StepError("sheets.bad_range", "permanent", f"key_column {key_col} is outside {params['range']}")
    if len(values) > n2 - n1 + 1:
        raise StepError("sheets.bad_range", "permanent", "more values than columns in the range")
    idx = nk - n1
    if idx >= len(values) or str(values[idx]) != key:
        raise StepError("sheets.key_mismatch", "permanent",
                        f"the value in column {key_col} must equal the key, or the row can never be found again")

    # 1. find the row that already holds this key
    keys = call(http, "GET", f"{BASE}/{sid}/values/{quote(_a1(sheet, f'{key_col}:{key_col}'), safe='')}",
                token=token, app="sheets").json().get("values", [])
    row_no = next((i + 1 for i, row in enumerate(keys) if row and str(row[0]) == key), None)

    # 2. update in place, or append. RAW so a value like "=HYPERLINK(...)" is stored as text, never evaluated.
    if row_no is not None:
        target = _a1(sheet, f"{c1}{row_no}:{c2}{row_no}")
        call(http, "PUT", f"{BASE}/{sid}/values/{quote(target, safe='')}", token=token, app="sheets",
             params={"valueInputOption": "RAW"}, json={"values": [values]})
        return {"action": "updated", "row": row_no}
    resp = call(http, "POST", f"{BASE}/{sid}/values/{quote(params['range'], safe='')}:append", token=token, app="sheets",
                params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"}, json={"values": [values]}).json()
    updated = (resp.get("updates") or {}).get("updatedRange", "")
    mm = re.search(r"(\d+)(?::[A-Z]+(\d+))?$", updated)
    return {"action": "appended", "row": int(mm.group(1)) if mm else None}
