"""The database of the running app: one connection per request, and loading data."""

import tempfile
from pathlib import Path

from flask import current_app, g

from .. import database as dbm
from .. import loading
from .. import settings as st
from ..portfolio import situations
from ..online_retail import SAMPLE_FOLDER
from ..synthetic import write_dataset


def database():
    if "db" not in g:
        g.db = dbm.connect(current_app.config["DB_PATH"])
    return g.db


def close_database(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def has_data() -> bool:
    return database().execute("SELECT EXISTS (SELECT 1 FROM sales)").fetchone()[0] == 1


def replace_data(folder, source: str) -> dict[str, int]:
    """Load a folder of CSV files in place of the current data.

    Everything is checked in a separate database first, so files with an error
    leave the current data as it was. The settings stay.
    """
    fresh = dbm.connect()
    try:
        counts = loading.load_folder(fresh, folder)
        settings = st.load(database())
        situations(fresh, settings)  # e.g. a supplier without deliveries
        st.save(fresh, settings)
        st.save_source(fresh, source)
        fresh.backup(database())
    finally:
        fresh.close()
    return counts


def load_uploads(uploads) -> dict[str, int]:
    """Load the uploaded files; `uploads` has one file per table, some maybe empty."""
    with tempfile.TemporaryDirectory() as folder:
        for table in loading.COLUMNS:
            upload = uploads.get(table)
            if upload and upload.filename:
                upload.save(Path(folder) / f"{table}.csv")
        return replace_data(folder, "uploaded files")


def load_sample() -> dict[str, int]:
    with tempfile.TemporaryDirectory() as folder:
        write_dataset(Path(folder))
        return replace_data(folder, st.SYNTHETIC)


def load_real_sample() -> dict[str, int]:
    """The packaged extract of real sales; supplier, costs and deliveries are assumed."""
    return replace_data(SAMPLE_FOLDER, st.REAL_SALES)
