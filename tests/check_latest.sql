with expected as (
    select event_id, max(updated_ms) as updated_ms
    from {{ source('feed', 'observations') }}
    group by event_id
)
select e.event_id
from expected e
left join {{ ref('latest_events') }} l on e.event_id = l.event_id
where l.event_id is null or l.updated_ms <> e.updated_ms
