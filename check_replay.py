"""Exercise two local loads and a late correction in an isolated warehouse."""
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from load import load


def observation(identifier, revision, magnitude):
    return {
        "id": identifier, "geometry": {"coordinates": [0, 0, 8.0]},
        "properties": {"net": "example", "type": "earthquake", "time": 1768435200000,
                       "updated": revision, "mag": magnitude},
    }


def build(data):
    load({"type": "FeatureCollection", "features": data}, "local")
    subprocess.run(["dbt", "build", "--profiles-dir", ".", "--target", "local"], check=True)


def main():
    root = Path(__file__).resolve().parent
    with TemporaryDirectory() as tmp:
        for directory in ("models", "tests"):
            shutil.copytree(root / directory, Path(tmp) / directory)
        for filename in ("dbt_project.yml", "profiles.yml"):
            shutil.copy(root / filename, tmp)
        previous = Path.cwd()
        try:
            os.chdir(tmp)
            old = observation("one", 1768435201000, 3.1)
            other = observation("two", 1768435203000, 2.0)
            revised = observation("one", 1768435202000, 3.9)
            build([old, other])
            # Revision arrives behind the global watermark. Also replay both originals.
            build([revised, old, other])
            with duckdb.connect("quakes.duckdb", read_only=True) as db:
                for table, count in [("usgs_raw.observations", 5),
                                     ("usgs_mart.event_revisions", 3),
                                     ("usgs_mart.latest_events", 2)]:
                    assert db.execute(f"select count(*) from {table}").fetchone() == (count,)
                assert db.execute(
                    "select earthquake_count, max_magnitude from usgs_mart.daily_activity"
                ).fetchall() == [(2, 3.9)]
            print("Replay and late correction checks passed.")
        finally:
            os.chdir(previous)


if __name__ == "__main__":
    main()
