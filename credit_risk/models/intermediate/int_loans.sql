-- One row per loan (tbl_loan_id). Co-funded loans (one row per lender in staging) are collapsed.
-- Decision (2026-11-16): a loan is a default if ANY lender marks it as default -> MAX(target).

WITH loans AS (

    SELECT
        tbl_loan_id,
        ANY_VALUE(customer_id)            AS customer_id,
        ANY_VALUE(country_id)             AS country_id,
        ANY_VALUE(loan_type)              AS loan_type,
        -- Decision (2026-11-20): 135 co-funded loans have lenders disagreeing (likely "new to that lender").
        -- ANY_VALUE picked either value and changed between builds (472 vs 477 new loans).
        -- Fixed rule: New if ANY lender says new (cautious, like MAX(target)).
        IF(COUNTIF(new_versus_repeat = 'New Loan') > 0, 'New Loan', 'Repeat Loan') AS new_versus_repeat,
        ANY_VALUE(total_amount)           AS total_amount,
        ANY_VALUE(total_amount_to_repay)  AS total_amount_to_repay,
        ANY_VALUE(disbursement_date)      AS disbursement_date,
        ANY_VALUE(due_date)               AS due_date,
        ANY_VALUE(duration)               AS duration,
        COUNT(DISTINCT lender_id)         AS lender_count,
        SUM(amount_funded_by_lender)      AS amount_funded_by_lenders,
        SUM(lender_portion_funded)        AS portion_funded_by_lenders,
        MAX(target)                       AS target
    FROM {{ ref('stg_loans') }}
    GROUP BY tbl_loan_id

)

SELECT
    *,
    -- Financial features (brief, milestone 5).
    -- Decision (2026-11-20): when the amount to repay is below the amount lent (56 loans),
    -- the charge is not trustworthy (possibly a remaining balance, not the contract), so the
    -- features are NULL and the loan is flagged. Zero charges (~24,000) are kept as real and flagged.
    CASE WHEN total_amount_to_repay >= total_amount
         THEN total_amount_to_repay - total_amount END                     AS interest_amount,
    CASE WHEN total_amount_to_repay >= total_amount
         THEN SAFE_DIVIDE(total_amount_to_repay, total_amount) END         AS repayment_ratio,
    IFNULL(total_amount_to_repay < total_amount, FALSE)                    AS is_negative_charge,
    IFNULL(total_amount_to_repay = total_amount, FALSE)                    AS is_zero_charge,
    -- Duration category (brief, milestone 5). Prefixes keep the buckets in order when sorted as text.
    CASE
        WHEN duration <= 7   THEN '1. up to 1 week'
        WHEN duration <= 14  THEN '2. 8-14 days'
        WHEN duration <= 31  THEN '3. 15-31 days'
        WHEN duration <= 62  THEN '4. 32-62 days'
        WHEN duration <= 92  THEN '5. 63-92 days'
        ELSE                      '6. over 92 days'
    END                                                     AS duration_bucket,
    -- Decision (2026-11-20): right-censoring. Data ends at the last disbursement date (2024-11-14).
    -- Loans due after that date had no known outcome when the data was collected, but are labelled 0.
    -- Keep them here; exclude them from model training and evaluation (phase 7).
    due_date <= MAX(disbursement_date) OVER ()               AS is_outcome_known,
    -- Date features
    EXTRACT(YEAR FROM disbursement_date)                    AS disbursement_year,
    EXTRACT(MONTH FROM disbursement_date)                   AS disbursement_month
FROM loans
