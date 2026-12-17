-- rule_id: R12
-- name: OPP_OPEN_CLOSEDATE_PAST
-- object: Opportunity
-- severity: WARN
-- description: Open opportunities must not have a CloseDate in the past.
-- action: Owner to update the CloseDate (slip) or close the deal as won/lost.
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'Open deal with CloseDate ' || strftime(o.CloseDate, '%Y-%m-%d') || ' (' ||
       date_diff('day', o.CloseDate, p.snapshot_date) || ' days overdue)' AS issue_detail
FROM opportunity o, params p
WHERE o.StageName IN (SELECT stage FROM stage_meta WHERE NOT is_closed)
  AND o.CloseDate < p.snapshot_date
