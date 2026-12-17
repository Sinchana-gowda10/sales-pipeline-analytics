-- rule_id: R25
-- name: OPP_LEAD_SOURCE_VALID
-- object: Opportunity
-- severity: WARN
-- description: LeadSource must be populated with a valid picklist value.
-- action: Owner to set LeadSource so marketing attribution is complete.
SELECT DISTINCT Id AS record_id, AccountId AS account_id, OwnerId AS owner_id,
       CASE WHEN LeadSource IS NULL THEN 'LeadSource is blank' ELSE 'Invalid LeadSource "' || LeadSource || '"' END AS issue_detail
FROM opportunity
WHERE LeadSource IS NULL OR LeadSource NOT IN (SELECT lead_source FROM lead_sources)
