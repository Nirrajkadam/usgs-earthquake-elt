{{ config(materialized='view') }}
select event_date, network, count(*) as earthquake_count, max(magnitude) as max_magnitude
from {{ ref('latest_events') }}
where event_type = 'earthquake'
group by event_date, network
