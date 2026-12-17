-- rule_id: R07
-- name: OPP_PROBABILITY_MATCHES_STAGE
-- object: Opportunity
-- severity: WARN
-- description: Probability must equal the default probability for the StageName.
-- action: Reset Probability to the stage default (or document the manual override).
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'Probability ' || coalesce(CAST(o.Probability AS VARCHAR), 'null') || '% but stage "' || o.StageName
       || '" expects ' || s.probability || '%' AS issue_detail
FROM opportunity o
JOIN stage_meta s ON s.stage = o.StageName
WHERE o.Probability IS NULL OR o.Probability <> s.probability
