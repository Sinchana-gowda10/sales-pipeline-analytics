-- rule_id: R21
-- name: PUR_SUBMITTED_DATE_CONSISTENT
-- object: Pursuit__c
-- severity: WARN
-- description: Submitted/Won pursuits need a Submitted_Date__c; not-yet-submitted ones must not have one.
-- action: Pursuit lead to enter the proposal submission date.
SELECT p.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       CASE WHEN p.Submitted_Date__c IS NULL THEN 'Status "' || p.Status__c || '" without Submitted_Date__c'
            ELSE 'Status "' || p.Status__c || '" but Submitted_Date__c is set' END AS issue_detail
FROM pursuit p
LEFT JOIN (SELECT DISTINCT Id, AccountId, OwnerId FROM opportunity) o ON o.Id = p.Opportunity__c
WHERE (p.Status__c IN ('Submitted', 'Won') AND p.Submitted_Date__c IS NULL)
   OR (p.Status__c IN ('Not Started', 'In Progress') AND p.Submitted_Date__c IS NOT NULL)
