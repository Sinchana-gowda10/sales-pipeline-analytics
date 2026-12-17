-- rule_id: R09
-- name: OPP_FORECAST_CATEGORY_CONSISTENT
-- object: Opportunity
-- severity: WARN
-- description: ForecastCategoryName must match the stage mapping.
-- action: Align the forecast category with the stage, or confirm the rep's manual forecast override with the manager.
SELECT DISTINCT o.Id AS record_id, o.AccountId AS account_id, o.OwnerId AS owner_id,
       'Forecast category "' || coalesce(o.ForecastCategoryName, 'null') || '" but stage "' || o.StageName
       || '" maps to "' || s.forecast_category || '"' AS issue_detail
FROM opportunity o
JOIN stage_meta s ON s.stage = o.StageName
WHERE o.ForecastCategoryName IS DISTINCT FROM s.forecast_category
