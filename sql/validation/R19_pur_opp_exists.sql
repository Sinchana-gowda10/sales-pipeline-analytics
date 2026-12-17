-- rule_id: R19
-- name: PUR_OPP_EXISTS
-- object: Pursuit__c
-- severity: BLOCK
-- description: Pursuit__c.Opportunity__c must exist in the Opportunity export.
-- action: Re-link the pursuit to the correct opportunity; excluded from pursuit metrics until fixed.
SELECT p.Id AS record_id, NULL AS account_id, p.Pursuit_Lead__c AS owner_id,
       'Opportunity__c ' || coalesce(p.Opportunity__c, 'blank') || ' not found' AS issue_detail
FROM pursuit p
WHERE p.Opportunity__c IS NULL OR p.Opportunity__c NOT IN (SELECT Id FROM opportunity)
