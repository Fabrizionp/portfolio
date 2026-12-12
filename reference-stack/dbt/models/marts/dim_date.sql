-- One row per calendar day of every year the orders or the stock snapshots touch. date_key is the integer yyyymmdd
-- the facts carry; date_day is also the time spine the semantic layer joins to for cumulative metrics.
with event_days as (

    select order_date as event_day from {{ ref('slv_orders') }}
    union all
    select snapshot_date from {{ ref('slv_inventory_daily') }}

),

bounds as (

    select
        date_trunc('year', min(event_day))::date                                      as first_day,
        (date_trunc('year', max(event_day)) + interval 1 year - interval 1 day)::date as last_day
    from event_days

),

days as (

    select unnest(generate_series(first_day, last_day, interval 1 day))::date as date_day
    from bounds

)

select
    (year(date_day) * 10000 + month(date_day) * 100 + day(date_day))::integer as date_key,
    date_day::date                                                            as date_day,
    date_trunc('week', date_day)::date                                        as week_start_date,
    date_trunc('month', date_day)::date                                       as month_start_date,
    year(date_day)::integer                                                   as calendar_year,
    quarter(date_day)::integer                                                as calendar_quarter,
    month(date_day)::integer                                                  as month_of_year,
    monthname(date_day)::varchar                                              as month_name,
    isodow(date_day)::integer                                                 as day_of_week,
    dayname(date_day)::varchar                                                as day_name,
    (isodow(date_day) >= 6)::boolean                                          as is_weekend
from days
