-- rule_id: R06
-- name: OPP_STAGE_PICKLIST
-- object: Opportunity
-- severity: BLOCK
-- description: StageName must be a valid picklist value (after case/whitespace standardisation).
-- action: Correct the StageName to a valid stage; check for an unofficial stage added outside the sales process.
SELECT DISTINCT Id AS record_id, AccountId AS account_id, OwnerId AS owner_id,
       'Invalid StageName "' || StageName || '"' AS issue_detail
FROM opportunity
WHERE StageName IS NOT NULL AND StageName NOT IN (SELECT stage FROM stage_meta)
