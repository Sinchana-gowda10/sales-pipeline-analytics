-- rule_id: R14
-- name: OPP_STALE_NO_ACTIVITY
-- object: Opportunity
-- severity: WARN
-- description: Open opportunities need activity in the last 60 days.
-- action: Owner to log next steps or close the deal; manager to review in the pipeline call.
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'No activity for ' || date_diff('day', coalesce(o.LastActivityDate, CAST(o.CreatedDate AS DATE)), p.snapshot_date)
       || ' days' AS issue_detail
FROM opportunity o, params p
WHERE o.StageName IN (SELECT stage FROM stage_meta WHERE NOT is_closed)
  AND date_diff('day', coalesce(o.LastActivityDate, CAST(o.CreatedDate AS DATE)), p.snapshot_date) > 60
