-- rule_id: R04
-- name: OPP_OWNER_MISSING
-- object: Opportunity
-- severity: WARN
-- description: Opportunity must have an OwnerId.
-- action: Assign an active owner. Reported against the account owner's region until fixed.
SELECT DISTINCT Id AS record_id, AccountId AS account_id, OwnerId AS owner_id,
       'OwnerId is blank (stage: ' || coalesce(StageName, '?') || ')' AS issue_detail
FROM opportunity
WHERE OwnerId IS NULL
