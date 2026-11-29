import httpx
from app.debug_faults import Fail429Transport


def test_first_n_sheets_requests_get_429_then_pass_through():
    inner = httpx.MockTransport(lambda r: httpx.Response(200, json={"ok": 1}))
    c = httpx.Client(transport=Fail429Transport(inner, "sheets.googleapis.com", 2, retry_after=3))
    assert [c.get("https://sheets.googleapis.com/x").status_code for _ in range(3)] == [429, 429, 200]
    assert c.get("https://sheets.googleapis.com/x").status_code == 200
    c2 = httpx.Client(transport=Fail429Transport(inner, "sheets.googleapis.com", 5))
    assert c2.get("https://gmail.googleapis.com/x").status_code == 200       # other hosts untouched
    r = httpx.Client(transport=Fail429Transport(inner, "sheets.googleapis.com", 1, retry_after=3)).get("https://sheets.googleapis.com/x")
    assert r.headers["retry-after"] == "3"
