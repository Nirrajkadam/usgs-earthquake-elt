"""Load one USGS GeoJSON feed into a raw, append-only observation table."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import dlt

FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"


def unpack(document):
    if document.get("type") != "FeatureCollection" or not document.get("features"):
        raise ValueError("Expected a nonempty USGS feature collection")
    for feature in document["features"]:
        p = feature["properties"]
        event_id = feature["id"]
        if not event_id or not p.get("time") or not p.get("updated"):
            raise ValueError("Missing event ID, event time or revision time")
        timestamp = datetime.fromtimestamp(p["time"] / 1000, tz=timezone.utc)
        yield {
            "event_id": event_id,
            "revision_id": f"{event_id}:{p['updated']}",
            "event_date": timestamp.date(),
            "event_time": timestamp,
            "updated_ms": int(p["updated"]),
            "network": p["net"],
            "event_type": p["type"],
            "magnitude": p.get("mag"),
            "depth_km": feature["geometry"]["coordinates"][2],
        }


def load(document, target):
    rows = list(unpack(document))
    if target == "bigquery":
        destination = dlt.destinations.bigquery(
            project_id=os.environ["GCP_PROJECT"], location=os.getenv("BQ_LOCATION", "US")
        )
    else:
        destination = dlt.destinations.duckdb("quakes.duckdb")
    pipeline = dlt.pipeline(pipeline_name="usgs_" + target,
                            destination=destination, dataset_name="usgs_raw",
                            pipelines_dir=str(Path(".dlt/pipelines").resolve()))
    info = pipeline.run(
        rows, table_name="observations", write_disposition="append",
        columns={"magnitude": {"data_type": "double", "nullable": True},
                 "depth_km": {"data_type": "double", "nullable": True}},
    )
    info.raise_on_failed_jobs()
    print(f"Loaded {len(rows)} observations into {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["local", "bigquery"], default="local")
    parser.add_argument("--file", type=Path, help="Replay a local GeoJSON file")
    args = parser.parse_args()
    if args.file:
        document = json.loads(args.file.read_text())
    else:
        with urlopen(FEED, timeout=45) as response:
            document = json.load(response)
    load(document, args.target)
