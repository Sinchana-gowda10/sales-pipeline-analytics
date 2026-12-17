-- Opportunity-grain reporting model (one row per clean opportunity).
-- Stage-derived fields (probability, forecast category, closed/won flags) come from
-- stage_meta so that rows flagged by R07/R08/R09 are reported consistently.
WITH stage_entry AS (
    SELECT OpportunityId, StageName, min(CreatedDate) AS entered
    FROM opp_history
    GROUP BY 1, 2
),
q AS (
    SELECT OwnerId, Month, sum(Quota_Amount) AS quota
    FROM quota
    GROUP BY 1, 2
)
SELECT
    o.Id                                              AS opportunity_id,
    o.Name                                            AS opportunity_name,
    o.AccountId                                       AS account_id,
    a.Name                                            AS account_name,
    coalesce(a.Industry, 'Unknown')                   AS industry,
    a.BillingCountry                                  AS billing_country,
    o.OwnerId                                         AS owner_id,
    coalesce(u.Name, 'Unassigned')                    AS owner_name,
    coalesce(u.Region__c, au.Region__c, 'Unassigned') AS region,
    coalesce(u.Team__c, 'Unassigned')                 AS team,
    o.StageName                                       AS stage,
    s.stage_order,
    o.Amount                                          AS amount,
    s.probability                                     AS probability,
    o.Probability                                     AS crm_probability,
    o.Amount * s.probability / 100.0                  AS weighted_amount,
    s.forecast_category,
    coalesce(o.LeadSource, 'Unknown')                 AS lead_source,
    o.Type                                            AS opp_type,
    CAST(o.CreatedDate AS DATE)                       AS created_date,
    CAST(o.CloseDate AS DATE)                         AS close_date,
    CAST(o.LastActivityDate AS DATE)                  AS last_activity_date,
    s.is_closed,
    s.is_won,
    CASE WHEN s.is_won THEN 'Won' WHEN s.is_closed THEN 'Lost' ELSE 'Open' END AS status,
    CAST(coalesce(se.entered, o.CreatedDate) AS DATE) AS stage_entered_date,
    greatest(0, date_diff('day', CAST(coalesce(se.entered, o.CreatedDate) AS DATE),
             CASE WHEN s.is_closed THEN CAST(o.CloseDate AS DATE) ELSE p.snapshot_date END)) AS days_in_stage,
    CASE WHEN s.is_closed THEN date_diff('day', CAST(o.CreatedDate AS DATE), CAST(o.CloseDate AS DATE)) END AS cycle_days,
    date_diff('day', CAST(o.CreatedDate AS DATE), p.snapshot_date) AS age_days,
    CAST(date_trunc('month', o.CloseDate) AS DATE)   AS close_month,
    year(o.CloseDate) || '-Q' || quarter(o.CloseDate) AS close_quarter,
    q.quota                                           AS owner_month_quota,
    p.snapshot_date
FROM opportunity o
JOIN stage_meta s ON s.stage = o.StageName
LEFT JOIN account a  ON a.Id = o.AccountId
LEFT JOIN users u    ON u.Id = o.OwnerId
LEFT JOIN users au   ON au.Id = a.OwnerId
LEFT JOIN stage_entry se ON se.OpportunityId = o.Id AND se.StageName = o.StageName
LEFT JOIN q ON q.OwnerId = o.OwnerId AND q.Month = date_trunc('month', o.CloseDate)
CROSS JOIN params p
ORDER BY o.Id
