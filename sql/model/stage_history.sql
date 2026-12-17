-- Stage-change log enriched with stage order, owner and region (one row per history row).
SELECT h.OpportunityId AS opportunity_id, h.StageName AS stage, s.stage_order,
       h.Amount AS amount, h.Probability AS probability, CAST(h.CloseDate AS DATE) AS close_date,
       h.CreatedDate AS changed_at, CAST(h.CreatedDate AS DATE) AS changed_date,
       f.owner_name, f.region, f.industry, f.status AS current_status
FROM opp_history h
JOIN stage_meta s ON s.stage = h.StageName
JOIN fact_opportunity f ON f.opportunity_id = h.OpportunityId
ORDER BY h.OpportunityId, h.CreatedDate
