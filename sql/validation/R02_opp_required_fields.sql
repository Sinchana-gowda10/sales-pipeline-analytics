-- rule_id: R02
-- name: OPP_REQUIRED_FIELDS
-- object: Opportunity
-- severity: BLOCK
-- description: Opportunity must have AccountId, Name, StageName, CloseDate and CreatedDate.
-- action: Populate the missing field(s) on the opportunity in Salesforce; the record is quarantined from reporting until fixed.
SELECT DISTINCT Id AS record_id, AccountId AS account_id, OwnerId AS owner_id,
       'Missing required field(s): ' || concat_ws(', ',
           CASE WHEN AccountId IS NULL THEN 'AccountId' END,
           CASE WHEN Name IS NULL THEN 'Name' END,
           CASE WHEN StageName IS NULL THEN 'StageName' END,
           CASE WHEN CloseDate IS NULL THEN 'CloseDate' END,
           CASE WHEN CreatedDate IS NULL THEN 'CreatedDate' END) AS issue_detail
FROM opportunity
WHERE AccountId IS NULL OR Name IS NULL OR StageName IS NULL OR CloseDate IS NULL OR CreatedDate IS NULL
