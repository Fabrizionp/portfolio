{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='line_key',
    post_hook="
        delete from {{ this }}
        where order_id in (select o.order_id from {{ ref('slv_orders') }} as o where o.order_status = 'cancelled')
    "
) }}

-- depends_on: {{ ref('brz_orders') }}
-- Incremental with a lookback. Every run re-reads two sets of lines: the ones loaded in the last `lookback_days`
-- (so a late or corrected line replaces the version already in the table) and every line of an order whose header
-- got a new version in that window (so a status change reaches lines loaded long before). Within what is re-read
-- the latest version of each line wins. Cancelled orders are not sales: their lines never enter, and the post-hook
-- removes the lines of an order whose cancellation arrived after its lines were already here.

with

{% if is_incremental() %}

    cutoff as (

        select
            coalesce(max(t.loaded_at), '1900-01-01'::timestamp)
            - interval {{ var('lookback_days') }} day as loaded_after
        from {{ this }} as t

    ),

    changed_orders as (

        select distinct o.order_id
        from {{ ref('brz_orders') }} as o
        cross join cutoff
        where o.loaded_at > cutoff.loaded_after

    ),

{% endif %}

lines as (

    select
        l.order_id || '-' || l.line_no as line_key,
        l.order_id,
        l.line_no,
        l.sku,
        l.quantity,
        l.unit_price,
        l.discount,
        l.loaded_at
    from {{ ref('brz_order_lines') }} as l
    {% if is_incremental() %}
        cross join cutoff
        where
            l.loaded_at > cutoff.loaded_after
            or l.order_id in (select c.order_id from changed_orders as c)
    {% endif %}
    qualify row_number() over (partition by l.order_id, l.line_no order by l.loaded_at desc) = 1

)

select
    l.line_key,
    l.order_id,
    l.line_no,
    o.channel_code,
    o.customer_id,
    o.order_ts,
    o.order_date,
    o.order_status,
    l.sku,
    p.category,
    l.quantity,
    l.unit_price,
    l.discount,
    round(l.quantity * l.unit_price - l.discount, 2)                            as net_revenue,
    round(l.quantity * p.unit_cost, 2)                                          as cogs,
    round(l.quantity * l.unit_price - l.discount - l.quantity * p.unit_cost, 2) as gross_profit,
    l.loaded_at
from lines as l
inner join {{ ref('slv_orders') }} as o on o.order_id = l.order_id
inner join {{ ref('brz_products') }} as p on p.sku = l.sku
where o.order_status <> 'cancelled'
