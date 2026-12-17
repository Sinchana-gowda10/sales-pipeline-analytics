-- rule_id: R22
-- name: HIST_STAGE_ORDER
-- object: OpportunityHistory
-- severity: WARN
-- description: Stage history must progress forward in time (no earlier timestamp on a later stage).
-- action: Raise with the CRM admin (integration or manual back-dating); stage ageing for this deal is approximate.
WITH h AS (
  SELECT h.OpportunityId, h.StageName, h.CreatedDate, s.stage_order,
         lag(s.stage_order) OVER (PARTITION BY h.OpportunityId ORDER BY h.CreatedDate) AS prev_order,
         lag(h.StageName) OVER (PARTITION BY h.OpportunityId ORDER BY h.CreatedDate) AS prev_stage
  FROM opp_history h JOIN stage_meta s ON s.stage = h.StageName)
SELECT h.OpportunityId AS record_id, any_value(o.AccountId) AS account_id, any_value(o.OwnerId) AS owner_id,
       'Stage "' || any_value(h.StageName) || '" logged before "' || any_value(h.prev_stage) || '"' AS issue_detail
FROM h LEFT JOIN opportunity o ON o.Id = h.OpportunityId
WHERE h.prev_order IS NOT NULL AND h.stage_order < h.prev_order
GROUP BY h.OpportunityId
