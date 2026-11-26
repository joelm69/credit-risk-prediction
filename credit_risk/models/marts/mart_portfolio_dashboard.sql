-- Slim table for the portfolio risk dashboard (Google Sheet -> Tableau Public).
-- Only the columns the five dashboard questions need; no lineage or leakage-prone columns.
-- Loan types with fewer than 100 loans are grouped as 'Other' (same rule as the chi-square check).

SELECT
    tbl_loan_id,
    disbursement_date,
    CASE
        WHEN COUNT(*) OVER (PARTITION BY loan_type) < 100 THEN 'Other'
        ELSE loan_type
    END                     AS loan_type_grouped,
    duration_bucket,
    new_versus_repeat,
    total_amount,
    target
FROM {{ ref('fct_loans') }}
