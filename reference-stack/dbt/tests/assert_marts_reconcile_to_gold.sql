-- The order-line fact reconciles to Gold to the cent, day by day and channel by channel: orders, units, net
-- revenue, cost and gross profit. A row here is a day and channel where the dimensional model and Gold disagree,
-- or that exists on one side only.
with marts as (

    select
        f.order_date,
        c.channel_code,
        count(distinct f.order_id) as orders,
        sum(f.quantity)            as units,
        sum(f.net_revenue)         as net_revenue,
        sum(f.cogs)                as cogs,
        sum(f.gross_profit)        as gross_profit
    from {{ ref('fct_order_lines') }} as f
    inner join {{ ref('dim_channel') }} as c on c.channel_key = f.channel_key
    group by 1, 2

),

gold as (

    select order_date, channel_code, orders, units, net_revenue, cogs, gross_profit
    from {{ ref('gld_sales_daily_by_channel') }}

)

select
    coalesce(m.order_date, g.order_date)     as order_date,
    coalesce(m.channel_code, g.channel_code) as channel_code,
    m.net_revenue                            as marts_net_revenue,
    g.net_revenue                            as gold_net_revenue,
    m.orders                                 as marts_orders,
    g.orders                                 as gold_orders
from marts as m
full outer join gold as g on g.order_date = m.order_date and g.channel_code = m.channel_code
where
    m.order_date is null
    or g.order_date is null
    or m.orders <> g.orders
    or m.units <> g.units
    or abs(m.net_revenue - g.net_revenue) > 0.005
    or abs(m.cogs - g.cogs) > 0.005
    or abs(m.gross_profit - g.gross_profit) > 0.005
