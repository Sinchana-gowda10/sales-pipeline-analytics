-- rule_id: R05
-- name: OPP_OWNER_ACTIVE
-- object: Opportunity
-- severity: WARN
-- description: Open opportunities must be owned by an active user that exists in the User export.
-- action: Reassign the open opportunity to an active rep (territory or manager decision).
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       CASE WHEN u.Id IS NULL THEN 'Owner ' || o.OwnerId || ' not found in User export'
            ELSE 'Open deal owned by inactive user ' || u.Name END AS issue_detail
FROM opportunity o
LEFT JOIN users u ON u.Id = o.OwnerId
WHERE o.OwnerId IS NOT NULL
  AND o.StageName IN (SELECT stage FROM stage_meta WHERE NOT is_closed)
  AND (u.Id IS NULL OR NOT u.IsActive)
