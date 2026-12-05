import importlib

from fastapi.testclient import TestClient


def _client(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "portraits").mkdir()
    (tmp_path / "index.html").write_text("<html>lemeau</html>")
    (tmp_path / "assets" / "a.js").write_text("console.log(1)")
    (tmp_path / "portraits" / "f_02.webp").write_bytes(b"img")
    (tmp_path.parent / "secret.txt").write_text("nope")
    monkeypatch.setenv("LEMEAU_WEB_DIR", str(tmp_path))
    import app.serve as serve
    importlib.reload(serve)
    return TestClient(serve.app)


def test_one_process_serves_the_web_app_and_the_api(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    assert c.get("/healthz").json() == {"status": "ok"}
    assert c.get("/api/health").json() == {"status": "ok"}
    assert "lemeau" in c.get("/").text
    assert "lemeau" in c.get("/anything/else").text            # unknown paths get the app
    assert c.get("/assets/a.js").text == "console.log(1)"
    assert c.get("/portraits/f_02.webp").content == b"img"


def test_paths_outside_the_web_folder_are_never_served(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    for p in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt"):
        assert "nope" not in c.get(p).text


def test_database_url_from_render_is_given_the_driver(monkeypatch):
    from app.db_url import database_url
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h:5432/d")
    assert database_url() == "postgresql+psycopg://u:p@h:5432/d"
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/d")
    assert database_url() == "postgresql+psycopg://u:p@h/d"
