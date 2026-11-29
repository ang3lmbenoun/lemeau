import copy
import json
import os
import pathlib

import pytest

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
BACKEND = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def wf1() -> dict:
    return json.loads((FIXTURES / "workflow_1.json").read_text())


@pytest.fixture
def mutate(wf1):
    def _m(fn):
        d = copy.deepcopy(wf1)
        fn(d)
        return d
    return _m


@pytest.fixture(scope="session")
def pg_url(tmp_path_factory):
    pgserver = pytest.importorskip("pgserver")
    srv = pgserver.get_server(tmp_path_factory.mktemp("pgdata"), cleanup_mode="stop")
    uri = srv.get_uri()
    return uri.replace("postgresql://", "postgresql+psycopg://", 1)


@pytest.fixture
def migrated(pg_url):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    os.environ["DATABASE_URL"] = pg_url
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    engine = create_engine(pg_url)
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    command.upgrade(cfg, "head")
    yield engine, cfg
    engine.dispose()
