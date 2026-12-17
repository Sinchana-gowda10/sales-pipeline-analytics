-- Clean Finance quota at owner-month grain with owner attributes.
SELECT q.OwnerId AS owner_id, u.Name AS owner_name, u.Region__c AS region,
       CAST(q.Month AS DATE) AS month, sum(q.Quota_Amount) AS quota
FROM quota q
JOIN users u ON u.Id = q.OwnerId
WHERE q.Quota_Amount > 0
GROUP BY ALL
ORDER BY owner_id, month
