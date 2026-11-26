-- int_loans + the macro indicators for the loan's country and disbursement year.
-- Decision (2026-11-17): indicators stop at 2023, so 2024 loans use 2023 values (LEAST(year, 2023)).
-- LEFT JOIN so a loan is never dropped if an indicator row is missing.

SELECT
    l.*,
    LEAST(l.disbursement_year, 2023) AS indicator_year,
    i.inflation,
    i.lending_rate,
    i.deposit_rate,
    i.interest_spread,
    i.real_interest_rate,
    i.exchange_rate,
    i.unemployment
FROM {{ ref('int_loans') }} AS l
LEFT JOIN {{ ref('int_indicators_by_year') }} AS i
    ON  i.country = l.country_id
    AND i.year    = LEAST(l.disbursement_year, 2023)
