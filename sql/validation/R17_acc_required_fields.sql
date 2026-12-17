-- rule_id: R17
-- name: ACC_REQUIRED_FIELDS
-- object: Account
-- severity: WARN
-- description: Accounts must have Name, Industry and BillingCountry.
-- action: Complete the account firmographics so industry/geo reporting is accurate.
SELECT Id AS record_id, Id AS account_id, OwnerId AS owner_id,
       'Missing field(s): ' || concat_ws(', ',
           CASE WHEN Name IS NULL THEN 'Name' END,
           CASE WHEN Industry IS NULL THEN 'Industry' END,
           CASE WHEN BillingCountry IS NULL THEN 'BillingCountry' END) AS issue_detail
FROM account
WHERE Name IS NULL OR Industry IS NULL OR BillingCountry IS NULL
