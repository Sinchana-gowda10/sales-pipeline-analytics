-- rule_id: R23
-- name: HIST_OPP_EXISTS
-- object: OpportunityHistory
-- severity: BLOCK
-- description: Every stage-history row must reference an opportunity in the export.
-- action: History rows for unknown opportunities are excluded; check for deleted records or export filter mismatch.
SELECT h.OpportunityId AS record_id, NULL AS account_id, NULL AS owner_id,
       count(*) || ' history row(s) for unknown opportunity' AS issue_detail
FROM opp_history h
WHERE h.OpportunityId NOT IN (SELECT Id FROM opportunity)
GROUP BY h.OpportunityId
