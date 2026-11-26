-- One row per country and year, one column per indicator (long -> wide again, but by indicator).
-- Decision (2026-11-19): keep the 7 indicators complete for Kenya 2021-2023;
-- drop precipitation (2022-2023 missing) and fossil_fuel_share (no Kenya data).

SELECT *
FROM (
    SELECT country, year, indicator, value
    FROM {{ ref('stg_economic_indicators') }}
)
PIVOT (MAX(value) FOR indicator IN (
    'inflation', 'lending_rate', 'deposit_rate', 'interest_spread',
    'real_interest_rate', 'exchange_rate', 'unemployment'
))
