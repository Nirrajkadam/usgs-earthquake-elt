{{ config(
    materialized='incremental', unique_key='event_id',
    incremental_strategy='merge' if target.type == 'bigquery' else 'delete+insert',
    partition_by={'field': 'event_date', 'data_type': 'date'} if target.type == 'bigquery' else none,
    cluster_by=['network', 'event_id'] if target.type == 'bigquery' else none
) }}

select r.*
from {{ ref('event_revisions') }} as r
{% if is_incremental() %}
left join {{ this }} as prior on prior.event_id = r.event_id
where prior.event_id is null or r.updated_ms > prior.updated_ms
{% endif %}
qualify row_number() over (partition by r.event_id order by r.updated_ms desc) = 1
