-- rule_id: R15
-- name: OPP_ON_INACTIVE_ACCOUNT
-- object: Opportunity
-- severity: WARN
-- description: Open opportunities must not sit on an inactive account.
-- action: Reactivate the account or close the opportunity; confirm with the account owner.
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'Open deal on inactive account "' || a.Name || '"' AS issue_detail
FROM opportunity o
JOIN account a ON a.Id = o.AccountId
WHERE o.StageName IN (SELECT stage FROM stage_meta WHERE NOT is_closed)
  AND a.IsActive__c = FALSE
