-- One row per SKU, type 1: the source keeps only the current name, cost and price, so a change of cost restates
-- history here exactly as it does in Silver. product_key is the surrogate the facts carry.
select
    {{ dbt_utils.generate_surrogate_key(['sku']) }}::varchar as product_key,
    sku::varchar                                             as sku,
    product_name::varchar                                    as product_name,
    case
        when size <> 'STD' and product_name like '% ' || size
            then left(product_name, length(product_name) - length(size) - 1)
        else product_name
    end::varchar                                             as product_line,
    category::varchar                                        as category,
    size::varchar                                            as size,
    unit_cost::decimal(10, 2)                                as unit_cost,
    unit_price::decimal(10, 2)                               as list_price,
    case_size::integer                                       as case_size
from {{ ref('brz_products') }}
