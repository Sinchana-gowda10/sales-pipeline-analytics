-- rule_id: R10
-- name: OPP_AMOUNT_VALID
-- object: Opportunity
-- severity: BLOCK
-- description: Amount must be populated and greater than zero.
-- action: Enter the deal value in Salesforce; quarantined from pipeline totals until fixed.
SELECT DISTINCT Id AS record_id, AccountId AS account_id, OwnerId AS owner_id,
       CASE WHEN Amount IS NULL THEN 'Amount is blank' ELSE 'Amount is ' || CAST(Amount AS VARCHAR) END AS issue_detail
FROM opportunity
WHERE Amount IS NULL OR Amount <= 0
