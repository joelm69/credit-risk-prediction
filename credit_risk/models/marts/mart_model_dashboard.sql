-- One row per loan for dashboard 2 (model performance), via Google Sheets -> Tableau Public.
-- Probabilities are out-of-fold: each loan was scored by a model that never trained on it,
-- so the performance shown is what Imara can expect on new loans (not the inflated in-sample view).

-- Kept narrow on purpose: Google Sheets imports stop at ~10 MB, and the wide version (11.5 MB)
-- was cut off at 51,118 rows. model_version stays in ml.loan_predictions for lineage.
SELECT
    tbl_loan_id,
    DATE(disbursement_date)                 AS disbursement_date,
    loan_type_grouped,
    new_versus_repeat,
    duration_bucket,
    total_amount,
    target,
    ROUND(probability, 4)                   AS probability,
    flagged,
    risk_band,
    -- The four cells of the confusion matrix, as short words a manager can read:
    -- Caught = true positive, Missed = false negative,
    -- False alarm = false positive, Cleared = true negative
    CASE
        WHEN flagged AND target = 1         THEN 'Caught'
        WHEN NOT flagged AND target = 1     THEN 'Missed'
        WHEN flagged AND target = 0         THEN 'False alarm'
        ELSE                                     'Cleared'
    END                                     AS outcome,
    is_2024,
    stress_flagged
FROM {{ source('ml', 'loan_predictions') }}
