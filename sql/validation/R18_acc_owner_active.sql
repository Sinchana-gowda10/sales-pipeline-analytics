-- rule_id: R18
-- name: ACC_OWNER_ACTIVE
-- object: Account
-- severity: WARN
-- description: Active accounts must be owned by an active user.
-- action: Reassign the account (and its open deals) to an active rep.
SELECT a.Id AS record_id, a.Id AS account_id, a.OwnerId AS owner_id,
       CASE WHEN u.Id IS NULL THEN 'Account owner ' || coalesce(a.OwnerId, 'blank') || ' not found'
            ELSE 'Account owned by inactive user ' || u.Name END AS issue_detail
FROM account a
LEFT JOIN users u ON u.Id = a.OwnerId
WHERE coalesce(a.IsActive__c, TRUE) AND (u.Id IS NULL OR NOT u.IsActive)
