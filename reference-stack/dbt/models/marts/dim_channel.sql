-- One row per channel, with the replenishment parameters the reorder macro reads. channel_key is the surrogate
-- the facts carry.
select
    {{ dbt_utils.generate_surrogate_key(['channel_code']) }}::varchar as channel_key,
    channel_code::varchar                                             as channel_code,
    channel_name::varchar                                             as channel_name,
    kind::varchar                                                     as channel_kind,
    supplied_from::varchar                                            as supplied_from,
    sells::boolean                                                    as is_sales_channel,
    lead_time_days::integer                                           as lead_time_days,
    purchase_frequency_days::integer                                  as purchase_frequency_days,
    safety_days::integer                                              as safety_days
from {{ ref('brz_channels') }}
