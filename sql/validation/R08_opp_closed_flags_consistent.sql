-- rule_id: R08
-- name: OPP_CLOSED_FLAGS_CONSISTENT
-- object: Opportunity
-- severity: WARN
-- description: IsClosed/IsWon flags must agree with StageName.
-- action: No action in reporting (flags are re-derived from StageName); raise with the CRM admin if it recurs.
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'IsClosed=' || coalesce(CAST(o.IsClosed AS VARCHAR), 'null') || ', IsWon=' || coalesce(CAST(o.IsWon AS VARCHAR), 'null')
       || ' inconsistent with stage "' || o.StageName || '"' AS issue_detail
FROM opportunity o
JOIN stage_meta s ON s.stage = o.StageName
WHERE o.IsClosed IS DISTINCT FROM s.is_closed OR o.IsWon IS DISTINCT FROM s.is_won
