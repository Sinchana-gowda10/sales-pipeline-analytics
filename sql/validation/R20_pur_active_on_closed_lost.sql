-- rule_id: R20
-- name: PUR_ACTIVE_ON_CLOSED_LOST
-- object: Pursuit__c
-- severity: WARN
-- description: A pursuit must not be active when its opportunity is Closed Lost.
-- action: Pursuit lead to set Status__c to Lost and release the bid team.
SELECT p.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'Pursuit status "' || p.Status__c || '" but opportunity ' || o.Id || ' is Closed Lost' AS issue_detail
FROM pursuit p
JOIN (SELECT DISTINCT Id, AccountId, OwnerId, StageName FROM opportunity) o ON o.Id = p.Opportunity__c
WHERE o.StageName = 'Closed Lost' AND p.Status__c IN ('Not Started', 'In Progress', 'Submitted')
