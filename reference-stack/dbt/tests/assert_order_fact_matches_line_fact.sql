-- The order fact and the line fact tell the same story: every order that became a sale has its lines, a cancelled
-- order has none, and the units and revenue of each order are those of its lines to the cent.
with lines as (

    select order_id, sum(quantity) as units, sum(net_revenue) as net_revenue
    from {{ ref('fct_order_lines') }}
    group by 1

)

select
    coalesce(o.order_id, l.order_id) as order_id,
    o.is_cancelled,
    o.net_revenue                    as order_net_revenue,
    l.net_revenue                    as line_net_revenue
from {{ ref('fct_orders') }} as o
full outer join lines as l on l.order_id = o.order_id
where
    o.order_id is null
    or (o.is_cancelled and l.order_id is not null)
    or (not o.is_cancelled and l.order_id is null)
    or o.units <> coalesce(l.units, 0)
    or abs(o.net_revenue - coalesce(l.net_revenue, 0)) > 0.005
