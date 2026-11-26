-- Exercise 1: Size of the loan book
-- Grain of stg_loans: one row per loan per lender
SELECT
  COUNT(*)                     AS total_rows,
  COUNT(DISTINCT tbl_loan_id)  AS loans,
  COUNT(DISTINCT customer_id)  AS customers,
  COUNT(DISTINCT lender_id)    AS lenders
FROM `credit-risk-515014.analytics.stg_loans`;
-- Result: 68,654 rows, 66,569 loans, 6,517 customers, 4 lenders.
-- 2,085 more rows than loans because co-funded loans have one row per lender.
-- fct_loans keeps 66,448 loans: the 121 due after the data ends (14 Nov 2024) have no known outcome.

-- Exercise 2: The overall default rate
-- Grain: one row per loan (fct_loans). Target = 1 if any lender reported a default.
SELECT
  COUNT(*)                          AS loans,
  SUM(target)                       AS defaults,
  ROUND(100 * AVG(target), 2)       AS default_rate_pct
FROM `credit-risk-515014.analytics.fct_loans`;
-- Result: 66,448 loans, 1,087 defaults, 1.64% default rate.
-- Imbalanced: always guessing "repaid" scores 98.36% accuracy and catches no defaulters.

-- Exercise 3: Which products default most
-- Grain: one row per loan (fct_loans), so co-funded loans count once
SELECT
  loan_type,
  COUNT(*)                         AS loans,
  SUM(target)                      AS defaults,
  ROUND(AVG(target) * 100, 2)      AS default_rate_pct
FROM `credit-risk-515014.analytics.fct_loans`
GROUP BY loan_type
ORDER BY default_rate_pct DESC;
-- Result: 16 loan types. Type_1 is 61,823 loans (93%) at 0.89%; Type_2 defaults at 40.82%
-- (343 loans), 46x Type_1. The top rates (Type_20 80%, Type_12 66.67%, Type_17 45.45%) rest on
-- 3-11 loans each: too few to trust. Types under 100 loans are grouped as 'Other' for the model.

-- Exercise 4: New vs repeat borrowers
SELECT
  new_versus_repeat,
  COUNT(*)                         AS loans,
  SUM(target)                      AS defaults,
  ROUND(AVG(target) * 100, 2)      AS default_rate_pct
FROM `credit-risk-515014.analytics.fct_loans`
GROUP BY new_versus_repeat
ORDER BY default_rate_pct DESC;
-- Result: New Loan 541 loans, 108 defaults, 19.96%; Repeat Loan 65,907 loans, 979 defaults, 1.49%.
-- Repeat borrowers have already repaid once, so part of the gap is selection, not cause.

-- Check: does the source's new/repeat label agree with the loan history we rebuilt?
SELECT
  new_versus_repeat,
  COUNTIF(prev_loan_count = 0)  AS no_earlier_loans_here,
  COUNTIF(prev_loan_count > 0)  AS has_earlier_loans_here
FROM `credit-risk-515014.analytics.fct_loans`
GROUP BY new_versus_repeat;
-- Result: all 541 New Loans have no earlier loan here (consistent). Of the Repeat Loans, 59,602
-- have an earlier loan here and 6,305 don't: their earlier loans were probably before the data starts.

-- Exercise 5: What the borrower is charged
-- Charge = total_amount_to_repay − total_amount (interest + fees), already in fct_loans as interest_amount
SELECT
  loan_type,
  COUNT(*)                                        AS loans,
  ROUND(AVG(total_amount), 0)                     AS avg_amount,
  ROUND(AVG(interest_amount), 0)                  AS avg_charge,
  ROUND(AVG(repayment_ratio - 1) * 100, 2)        AS avg_charge_pct,
  ROUND(APPROX_QUANTILES(repayment_ratio - 1, 2)[OFFSET(1)] * 100, 2) AS median_charge_pct
FROM `credit-risk-515014.analytics.fct_loans`
GROUP BY loan_type
ORDER BY loans DESC;
-- Result: Type_1 averages KES 9,500 with a 1.70% charge (median 0.70%). Charges rise with risk:
-- Type_7 4.16%, Type_5 7.70%, Type_4 9.82%, Type_2 12.24% (median 9.39%). Mean > median for most
-- types, so a few expensive loans pull the average up. Type_9 is large (KES 163,805) but cheap (1.51%).

-- Exercise 6: Disbursement month by month
SELECT
  DATE_TRUNC(disbursement_date, MONTH)       AS month,
  COUNT(*)                                   AS loans,
  ROUND(SUM(total_amount), 0)                AS amount_lent,
  SUM(target)                                AS defaults,
  ROUND(AVG(target) * 100, 2)                AS default_rate_pct
FROM `credit-risk-515014.analytics.fct_loans`
GROUP BY month
ORDER BY month;
-- Result: 38 months, Oct 2021 to Nov 2024. Before July 2022: tens to hundreds of loans a month at
-- 12-62% default. From July 2022 volume jumps to 11,983+ a month (peak Sep 2022: 14,752) at ~0.5-1.5%:
-- that is when Type_1 starts. 2024 has 1,691 loans and no Type_1 (the model's drift problem).


-- Exercise 7: Customers who borrowed more than once
-- Step 1 (CTE): one row per customer
WITH per_customer AS (
  SELECT
    customer_id,
    COUNT(*)       AS loans,
    SUM(target)    AS defaults
  FROM `credit-risk-515014.analytics.fct_loans`
  GROUP BY customer_id
)
-- Step 2: summarise the customers
SELECT
  COUNT(*)                                          AS customers,
  COUNTIF(loans > 1)                                AS borrowed_more_than_once,
  ROUND(COUNTIF(loans > 1) / COUNT(*) * 100, 2)     AS pct_repeat_customers,
  ROUND(AVG(loans), 1)                              AS avg_loans_per_customer,
  MAX(loans)                                        AS most_loans_one_customer
FROM per_customer;
-- Result: 6,487 customers (fct_loans; 6,517 in stg_loans before the 121 unfinished loans are dropped),
-- 5,161 borrowed more than once (79.56%), 10.2 loans per customer on average, most for one customer: 206.

-- Exercise 8: Default rate by loan duration
SELECT
  CASE
    WHEN duration <= 7   THEN '1. up to 1 week'
    WHEN duration <= 14  THEN '2. 8-14 days'
    WHEN duration <= 31  THEN '3. 15-31 days'
    WHEN duration <= 62  THEN '4. 32-62 days'
    WHEN duration <= 92  THEN '5. 63-92 days'
    ELSE                      '6. over 92 days'
  END                                   AS duration_bucket,
  COUNT(*)                              AS loans,
  SUM(target)                           AS defaults,
  ROUND(AVG(target) * 100, 2)           AS default_rate_pct
FROM `credit-risk-515014.analytics.fct_loans`
GROUP BY duration_bucket
ORDER BY duration_bucket;
-- Result: default rate climbs with duration: up to 1 week 1.12% (63,744 loans), 8-14 days 8.81%,
-- 15-31 days 13.59%, 32-62 days 15.25%, 63-92 days 24.64%, over 92 days 59.15% (71 loans).
-- "Climbs with", not "causes": longer loans are also different products.


-- Exercise 9: Rank lenders inside each product
-- Grain: stg_loans = one row per loan per lender (lender_id lives here)
WITH lender_product AS (
  SELECT
    loan_type,
    lender_id,
    COUNT(*)                              AS loans_funded,
    ROUND(SUM(amount_funded_by_lender))   AS amount_funded
  FROM `credit-risk-515014.analytics.stg_loans`
  GROUP BY loan_type, lender_id
)
SELECT
  loan_type,
  lender_id,
  loans_funded,
  amount_funded,
  RANK() OVER (PARTITION BY loan_type ORDER BY amount_funded DESC)  AS rank_in_product
FROM lender_product
ORDER BY loan_type, rank_in_product;
-- Result: 35 lender-product rows. Lender 267278 dominates: 64,714 of 68,654 rows, 14 products, and it
-- funds every Type_1 loan (KES 119.6M). Lender 251804 is next (3,491 rows, 13 products).
-- RANK gives ties the same rank and skips the next (Type_16: 1, 1, 3).

-- Exercise 10: Read the macro table
-- Long format (stg_economic_indicators): one row per country, indicator and year that HAS a value
SELECT
  country,
  indicator,
  COUNT(*)              AS years_with_data,
  MIN(year)             AS first_year,
  MAX(year)             AS last_year,
  ROUND(AVG(value), 2)  AS avg_value
FROM `credit-risk-515014.analytics.stg_economic_indicators`
GROUP BY country, indicator
ORDER BY country, indicator;
-- Result: 24 country-indicator pairs (Kenya, Ghana, Cote d'Ivoire), 2001-2023. Coverage differs:
-- exchange rate and inflation have all 23 years; fossil_fuel_share stops in 2014, precipitation in 2021.

-- Exercise 11: Find the gaps in the macro data
-- Missing values have NO row in the long table, so build every expected (country, indicator, year)
-- and keep the ones with no match: an "anti-join".
WITH pairs AS (
  SELECT DISTINCT country, indicator
  FROM `credit-risk-515014.analytics.stg_economic_indicators`
),
expected AS (
  SELECT p.country, p.indicator, year
  FROM pairs AS p
  CROSS JOIN UNNEST(GENERATE_ARRAY(2001, 2023)) AS year
)
SELECT
  e.country,
  e.indicator,
  COUNT(*)                                    AS missing_years,
  STRING_AGG(CAST(e.year AS STRING), ', ' ORDER BY e.year) AS which_years
FROM expected AS e
LEFT JOIN `credit-risk-515014.analytics.stg_economic_indicators` AS s
  ON  s.country = e.country
  AND s.indicator = e.indicator
  AND s.year = e.year
WHERE s.year IS NULL
GROUP BY e.country, e.indicator
ORDER BY missing_years DESC;
-- Result: 10 pairs have gaps. Cote d'Ivoire's four interest-rate series miss 10 years each
-- (2001-04, 2018-23); fossil_fuel_share misses 2015-23 in all three countries; precipitation misses
-- 2022-23. No indicator has 2024, so 2024 loans get the latest year available (lending_rate 2023).


-- Model check 1: batch predictions (ml.loan_predictions, out-of-fold scores, threshold 0.8)
SELECT
  COUNT(*)                                   AS total_rows,
  COUNTIF(flagged)                           AS flagged_loans,
  COUNTIF(flagged AND target = 1)            AS defaults_caught,
  SUM(target)                                AS total_defaults,
  ROUND(COUNTIF(flagged AND target = 1) / SUM(target) * 100, 1)        AS recall_pct,
  ROUND(COUNTIF(flagged AND target = 1) / COUNTIF(flagged) * 100, 1)   AS precision_pct,
  COUNTIF(is_2024)                           AS loans_2024,
  COUNTIF(stress_flagged)                    AS stress_flagged_2024,
  COUNTIF(stress_flagged AND target = 1)     AS stress_caught_2024
FROM `credit-risk-515014.ml.loan_predictions`;
-- Result: 66,448 rows, 2,680 flagged, 437 caught of 1,087 defaults: recall 40.2%, precision 16.3%.
-- 2024 stress test (model trained on 2021-23 only): 1,691 loans, 594 flagged (35.1%), 80 caught.

-- Model check 2: confusion matrix from the dbt mart (must sum to 66,448)
SELECT outcome, COUNT(*) AS loans
FROM `credit-risk-515014.analytics.mart_model_dashboard`
GROUP BY outcome
ORDER BY loans;
-- Result: Caught 437, Missed 650, False alarm 2,243, Cleared 63,118 (sum 66,448).

-- Export for the Tableau Sheet (Imara Credit - Model Performance): 66,448 rows, 13 columns, 6.3 MB
SELECT * FROM `credit-risk-515014.analytics.mart_model_dashboard`;