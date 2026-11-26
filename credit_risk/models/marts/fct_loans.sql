-- Final table: one row per loan, all features, the target.
-- Feeds Tableau (via Google Sheets) and model training.

SELECT
    l.*,
    h.prev_loan_count,
    h.prev_loans_settled,
    h.prev_defaults,
    h.prev_default_rate,
    h.prev_avg_amount,
    h.days_since_prev_loan
FROM {{ ref('int_loans_with_indicators') }} AS l
LEFT JOIN {{ ref('int_customer_history') }} AS h
    USING (tbl_loan_id)
-- Decision (2026-11-20): drop the 121 loans due after the data ends (outcome unknown, labelled 0).
-- They stay in int_loans, flagged is_outcome_known = FALSE.
WHERE l.is_outcome_known
