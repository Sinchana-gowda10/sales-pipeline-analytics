-- rule_id: R24
-- name: QUOTA_ROW_VALID
-- object: Quota
-- severity: WARN
-- description: Quota rows need a known owner, a positive amount and a unique owner-month.
-- action: Ask Finance (FP&A) to correct the quota file; the row is excluded from attainment.
WITH q AS (SELECT *, count(*) OVER (PARTITION BY OwnerId, Month) AS c FROM quota)
SELECT q.OwnerId || '|' || strftime(q.Month, '%Y-%m') AS record_id, NULL AS account_id, q.OwnerId AS owner_id,
       concat_ws('; ',
         CASE WHEN u.Id IS NULL THEN 'OwnerId not in User export' END,
         CASE WHEN q.Quota_Amount IS NULL OR q.Quota_Amount <= 0 THEN 'Quota_Amount not positive' END,
         CASE WHEN q.c > 1 THEN 'duplicate owner-month row' END) AS issue_detail
FROM q LEFT JOIN users u ON u.Id = q.OwnerId
WHERE u.Id IS NULL OR q.Quota_Amount IS NULL OR q.Quota_Amount <= 0 OR q.c > 1
