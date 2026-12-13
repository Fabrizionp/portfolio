-- On as_of_date the snapshot fact carries the stock Gold reports, for every channel and SKU that has a snapshot.
with snapshot as (

    select c.channel_code, p.sku, f.on_hand, f.on_order
    from {{ ref('fct_inventory_daily') }} as f
    inner join {{ ref('dim_channel') }} as c on c.channel_key = f.channel_key
    inner join {{ ref('dim_product') }} as p on p.product_key = f.product_key
    where f.snapshot_date = '{{ var("as_of_date") }}'::date

)

select s.channel_code, s.sku, s.on_hand, g.on_hand as gold_on_hand, s.on_order, g.on_order as gold_on_order
from snapshot as s
left join {{ ref('gld_inventory_needs') }} as g on g.channel_code = s.channel_code and g.sku = s.sku
where
    g.sku is null
    or g.on_hand <> s.on_hand
    or g.on_order <> s.on_order
