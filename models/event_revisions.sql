{{ config(
    materialized='incremental', unique_key='revision_id',
    incremental_strategy='merge' if target.type == 'bigquery' else 'delete+insert',
    partition_by={'field': 'event_date', 'data_type': 'date'} if target.type == 'bigquery' else none,
    cluster_by=['network', 'event_id'] if target.type == 'bigquery' else none
) }}

with ranked as (
    select event_id, revision_id, event_time, event_date, updated_ms,
           network, event_type, magnitude, depth_km,
           row_number() over (partition by revision_id order by _dlt_load_id desc, _dlt_id) as rn
    from {{ source('feed', 'observations') }} as raw_feed
    {% if is_incremental() %}
    where not exists (
        select 1 from {{ this }} as known where known.revision_id = raw_feed.revision_id
    )
    {% endif %}
)
select event_id, revision_id, event_time, event_date, updated_ms,
       network, event_type, magnitude, depth_km
from ranked where rn = 1
