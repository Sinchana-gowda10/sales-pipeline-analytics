-- rule_id: R03
-- name: OPP_ACCOUNT_EXISTS
-- object: Opportunity
-- severity: BLOCK
-- description: Opportunity AccountId must exist in the Account export (referential integrity).
-- action: Re-parent the opportunity to the correct account, or include the missing account in the export filter.
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'AccountId ' || o.AccountId || ' not found in Account export' AS issue_detail
FROM opportunity o
LEFT JOIN account a ON a.Id = o.AccountId
WHERE o.AccountId IS NOT NULL AND a.Id IS NULL
