-- rule_id: R13
-- name: OPP_CLOSEDATE_BEFORE_CREATED
-- object: Opportunity
-- severity: WARN
-- description: CloseDate must not be earlier than CreatedDate.
-- action: Correct the CloseDate; it distorts sales-cycle metrics.
SELECT DISTINCT Id AS record_id, AccountId AS account_id, OwnerId AS owner_id,
       'CloseDate ' || strftime(CloseDate, '%Y-%m-%d') || ' is before CreatedDate ' || strftime(CreatedDate, '%Y-%m-%d') AS issue_detail
FROM opportunity
WHERE CloseDate < CAST(CreatedDate AS DATE)
