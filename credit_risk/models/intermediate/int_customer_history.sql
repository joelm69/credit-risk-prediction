-- For each loan: what was known about the customer ON THE DAY the loan was disbursed.
--
-- Two leakage rules:
--   1. Only loans disbursed STRICTLY BEFORE this one count (no same-day or future loans).
--   2. A previous loan's outcome (default or repaid) is only known once its due date has passed.
--      A loan still running on this loan's disbursement date counts as a previous loan,
--      but its target must not be used yet.

WITH loans AS (
    SELECT tbl_loan_id, customer_id, disbursement_date, due_date, total_amount, target
    FROM {{ ref('int_loans') }}
)

SELECT
    l.tbl_loan_id,
    COUNT(p.tbl_loan_id)                                                    AS prev_loan_count,
    COUNTIF(p.due_date < l.disbursement_date)                               AS prev_loans_settled,
    COUNTIF(p.due_date < l.disbursement_date AND p.target = 1)              AS prev_defaults,
    SAFE_DIVIDE(
        COUNTIF(p.due_date < l.disbursement_date AND p.target = 1),
        COUNTIF(p.due_date < l.disbursement_date)
    )                                                                       AS prev_default_rate,
    AVG(p.total_amount)                                                     AS prev_avg_amount,
    DATE_DIFF(l.disbursement_date, MAX(p.disbursement_date), DAY)           AS days_since_prev_loan
FROM loans AS l
LEFT JOIN loans AS p
    ON  p.customer_id = l.customer_id
    AND p.disbursement_date < l.disbursement_date
GROUP BY l.tbl_loan_id, l.disbursement_date
