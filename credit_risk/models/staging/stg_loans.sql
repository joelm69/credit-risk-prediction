-- One row per loan per lender (same grain as train.csv), duplicates removed.
-- A duplicate is a second copy of the same id, from a producer resend or a consumer reload.
-- Keep the first copy that arrived.
--
-- Decision (2026-11-20): total_amount_to_repay = 0 is a placeholder for missing (4 loans),
-- not a real amount, so it becomes NULL.

SELECT * REPLACE (NULLIF(total_amount_to_repay, 0) AS total_amount_to_repay)
FROM {{ source('raw', 'loans_raw') }}
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY loaded_at, kafka_offset) = 1
