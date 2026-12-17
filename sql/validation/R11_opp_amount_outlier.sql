-- rule_id: R11
-- name: OPP_AMOUNT_OUTLIER
-- object: Opportunity
-- severity: WARN
-- description: Amount more than 20x the median deal size (possible extra zeros).
-- action: Confirm the deal value with the owner; correct if it is a keying error.
WITH med AS (SELECT median(Amount) AS m FROM opportunity WHERE Amount > 0)
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'Amount ' || CAST(round(o.Amount, 0) AS BIGINT) || ' is ' || CAST(round(o.Amount / med.m, 0) AS BIGINT)
       || 'x the median deal (' || CAST(round(med.m, 0) AS BIGINT) || ')' AS issue_detail
FROM opportunity o, med
WHERE o.Amount > 20 * med.m
