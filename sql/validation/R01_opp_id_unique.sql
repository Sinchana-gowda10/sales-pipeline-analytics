-- rule_id: R01
-- name: OPP_ID_UNIQUE
-- object: Opportunity
-- severity: BLOCK
-- description: Opportunity Id must be unique in the export.
-- action: Duplicate export rows are removed automatically (latest LastModifiedDate kept). If two Salesforce records exist, merge them.
SELECT Id AS record_id, any_value(AccountId) AS account_id, any_value(OwnerId) AS owner_id,
       'Opportunity Id appears ' || count(*) || ' times in the export' AS issue_detail
FROM opportunity
GROUP BY Id
HAVING count(*) > 1
