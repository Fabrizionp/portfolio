-- One row per order, every status, the latest version: the grain for counting orders and cancellations. A
-- cancelled order has no sold line, so its units and revenue are 0, and is_cancelled says why.
with lines as (

    select
        order_id,
        count(*)          as line_count,
        sum(quantity)     as units,
        sum(net_revenue)  as net_revenue,
        sum(cogs)         as cogs,
        sum(gross_profit) as gross_profit
    from {{ ref('fct_order_lines') }}
    group by 1

)

select
    o.order_id::varchar                                 as order_id,
    d.date_key::integer                                 as date_key,
    o.order_date::date                                  as order_date,
    c.channel_key::varchar                              as channel_key,
    o.customer_id::varchar                              as customer_id,
    o.order_status::varchar                             as order_status,
    (o.order_status = 'cancelled')::boolean             as is_cancelled,
    coalesce(l.line_count, 0)::integer                  as line_count,
    coalesce(l.units, 0)::integer                       as units,
    coalesce(l.net_revenue, 0)::decimal(18, 2)          as net_revenue,
    coalesce(l.cogs, 0)::decimal(18, 2)                 as cogs,
    coalesce(l.gross_profit, 0)::decimal(18, 2)         as gross_profit
from {{ ref('slv_orders') }} as o
left join lines as l on l.order_id = o.order_id
left join {{ ref('dim_date') }} as d on d.date_day = o.order_date
left join {{ ref('dim_channel') }} as c on c.channel_code = o.channel_code
