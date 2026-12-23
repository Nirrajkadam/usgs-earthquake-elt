# USGS earthquake ELT

**Python · dlt · dbt · DuckDB · BigQuery**

The USGS feed can report the same earthquake several times and revise its magnitude later. This pipeline keeps the revisions and counts each observed event once in daily reports.

[Loader](load.py) · [Incremental models](models/) · [Replay test](check_replay.py) · [BigQuery setup](#bigquery-deployment)

## How a correction moves through the pipeline

The [replay test](check_replay.py) loads two synthetic earthquakes. The next batch repeats both and revises the first magnitude from 3.1 to 3.9. That correction is older than the second earthquake's last update. A single global timestamp cutoff would miss it.

| Relation | After first load | After replay and correction | Grain |
| --- | ---: | ---: | --- |
| `usgs_raw.observations` | 2 | 5 | One received observation |
| [event_revisions](models/event_revisions.sql) | 2 | 3 | One event ID and update timestamp |
| [latest_events](models/latest_events.sql) | 2 | 2 | Latest known revision of each event |
| [daily_activity](models/daily_activity.sql) | 1 | 1 | UTC date and network |

The daily count stays at two and the maximum magnitude changes to 3.9.

1. Python fetches the [USGS past-day GeoJSON feed](https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson). dlt appends selected fields to the raw table.
2. dbt identifies unseen revisions, removes repeated observations and compares each event with its own latest update.
3. A view groups earthquakes by UTC date and reporting network. The [schema tests](models/schema.yml) check keys and relationships. A [separate check](tests/check_latest.sql) compares each reporting record with the highest update timestamp in the source.

## Run locally

Use Python 3.12. The default destination is a local DuckDB file.

```bash
git clone https://github.com/Nirrajkadam/usgs-earthquake-elt.git
cd usgs-earthquake-elt
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python load.py
dbt build --profiles-dir .
dbt show --profiles-dir . --select daily_activity --limit 5
```

Run `python check_replay.py` for a deterministic test with synthetic input in a temporary database. To replay a saved USGS response, run `python load.py --file /path/to/feed.geojson` and repeat the dbt build.

### Local verification

I loaded the same 207-observation feed twice in DuckDB. The raw table contained 414 observations, while both incremental models contained 207 rows. The separate correction test passed. Feed counts vary by retrieval time.

## BigQuery deployment

The BigQuery configuration has been parsed locally. The live warehouse has not been deployed. Both incremental models use `merge`, partition by `event_date` and cluster by `network` and `event_id`. The dbt profile sets a maximum of 1,000,000,000 bytes billed per query. This setting does not cap total project spend.

Use a Google Cloud project with BigQuery enabled and support for DML. Review [sandbox restrictions](https://cloud.google.com/bigquery/docs/sandbox) and project quotas first. The executing identity needs permission to create jobs, create or access the datasets and write their tables. Use the same location for `usgs_raw` and `usgs_mart`. Keep credentials outside the repository.

```bash
export GCP_PROJECT="your-project-id"
export GOOGLE_CLOUD_PROJECT="$GCP_PROJECT"
export BQ_LOCATION="US"
gcloud auth application-default login
dbt debug --profiles-dir . --target bigquery
python load.py --target bigquery
dbt build --profiles-dir . --target bigquery
```

Run `dbt parse --profiles-dir . --target bigquery --no-partial-parse` to inspect the project configuration without building warehouse tables.

## Limits

The rolling feed only covers the past day. A missed collection can leave a gap. An event leaving the feed does not delete its history. This example assumes a revision timestamp identifies a single version of an event. Incremental models avoid rewriting unchanged records but still scan historical keys to catch late revisions. At larger volumes, measure those scans before choosing a narrower update window.
