-- Wide (one column per year) -> long (one row per country, indicator, year).
-- UNPIVOT drops NULL cells by default, so a missing value simply has no row.
-- Indicator names are shortened to snake_case so they can become column names later.

WITH long AS (

    SELECT
        Country    AS country,
        Indicator  AS indicator_name,
        CAST(SUBSTR(year_column, 3) AS INT64) AS year,   -- 'YR2023' -> 2023
        value
    FROM {{ source('raw', 'economic_indicators') }}
    UNPIVOT (value FOR year_column IN (
        YR2001, YR2002, YR2003, YR2004, YR2005, YR2006, YR2007, YR2008,
        YR2009, YR2010, YR2011, YR2012, YR2013, YR2014, YR2015, YR2016,
        YR2017, YR2018, YR2019, YR2020, YR2021, YR2022, YR2023
    ))

)

SELECT
    country,
    CASE indicator_name
        WHEN 'Inflation, consumer prices (annual %)'                       THEN 'inflation'
        WHEN 'Official exchange rate (LCU per US$, period average)'        THEN 'exchange_rate'
        WHEN 'Real interest rate (%)'                                      THEN 'real_interest_rate'
        WHEN 'Average precipitation in depth (mm per year)'                THEN 'precipitation'
        WHEN 'Deposit interest rate (%)'                                   THEN 'deposit_rate'
        WHEN 'Lending interest rate (%)'                                   THEN 'lending_rate'
        WHEN 'Interest rate spread (lending rate minus deposit rate, %)'   THEN 'interest_spread'
        WHEN 'Fossil fuel energy consumption (% of total)'                 THEN 'fossil_fuel_share'
        WHEN 'Unemployment rate'                                           THEN 'unemployment'
    END AS indicator,
    indicator_name,
    year,
    value
FROM long
