-- One row per sold order line: the grain of slv_order_lines (latest version, cancelled orders excluded), keyed to
-- the conformed dimensions. Every measure is additive. The keys are looked up with left joins and the contract
-- declares them not null, so a line whose day, channel or SKU has no dimension row fails the build instead of
-- disappearing; assert_marts_reconcile_to_gold holds the fact to Gold to the cent.
select
    l.line_key::varchar                                 as order_line_key,
    l.order_id::varchar                                 as order_id,
    l.line_no::integer                                  as line_no,
    d.date_key::integer                                 as date_key,
    l.order_date::date                                  as order_date,
    c.channel_key::varchar                              as channel_key,
    p.product_key::varchar                              as product_key,
    l.customer_id::varchar                              as customer_id,
    l.order_status::varchar                             as order_status,
    l.quantity::integer                                 as quantity,
    l.unit_price::decimal(10, 2)                        as unit_price,
    round(l.quantity * l.unit_price, 2)::decimal(18, 2) as gross_revenue,
    l.discount::decimal(18, 2)                          as discount,
    l.net_revenue::decimal(18, 2)                       as net_revenue,
    l.cogs::decimal(18, 2)                              as cogs,
    l.gross_profit::decimal(18, 2)                      as gross_profit
from {{ ref('slv_order_lines') }} as l
left join {{ ref('dim_date') }} as d on d.date_day = l.order_date
left join {{ ref('dim_channel') }} as c on c.channel_code = l.channel_code
left join {{ ref('dim_product') }} as p on p.sku = l.sku
