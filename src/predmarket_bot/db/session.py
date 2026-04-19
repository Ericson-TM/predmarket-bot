from importlib import resources
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text


def get_engine(db_path: str) -> Engine:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        echo=False,
        future=True,
        # check_same_thread=False is required for APScheduler's thread pool;
        # callers must not share individual Connection objects across threads.
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_wal(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    schema_text = resources.files("predmarket_bot.db").joinpath("schema.sql").read_text()
    with engine.begin() as conn:
        for stmt in schema_text.split(";"):
            stmt = stmt.strip()
            if stmt:
                conn.execute(text(stmt))
