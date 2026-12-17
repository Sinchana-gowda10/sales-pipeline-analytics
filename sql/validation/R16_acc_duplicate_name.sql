-- rule_id: R16
-- name: ACC_DUPLICATE_NAME
-- object: Account
-- severity: WARN
-- description: Account names must be unique (case/whitespace-insensitive).
-- action: Review for a duplicate account and merge in Salesforce (Account > Merge).
WITH n AS (SELECT Id, Name, OwnerId, lower(trim(Name)) AS k FROM account WHERE Name IS NOT NULL),
d AS (SELECT k, count(*) AS c FROM n GROUP BY k HAVING count(*) > 1)
SELECT n.Id AS record_id, n.Id AS account_id, n.OwnerId AS owner_id,
       'Account name "' || n.Name || '" is shared by ' || d.c || ' accounts' AS issue_detail
FROM n JOIN d USING (k)
