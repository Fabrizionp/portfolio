-- Periodic snapshot: one row per day, channel and SKU, from slv_inventory_daily (a snapshot delivered twice
-- counts once). on_hand and on_order are semi-additive: they add across channels and products, never across days;
-- the semantic layer declares that, so "units on hand" over a period means the last day of it.
select
    d.date_key::integer       as date_key,
    i.snapshot_date::date     as snapshot_date,
    c.channel_key::varchar    as channel_key,
    p.product_key::varchar    as product_key,
    i.on_hand::integer        as on_hand,
    i.on_order::integer       as on_order
from {{ ref('slv_inventory_daily') }} as i
left join {{ ref('dim_date') }} as d on d.date_day = i.snapshot_date
left join {{ ref('dim_channel') }} as c on c.channel_code = i.channel_code
left join {{ ref('dim_product') }} as p on p.sku = i.sku
