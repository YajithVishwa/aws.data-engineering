-- Always filter on region and dt: they are projected partitions and keep the scan small.

-- Access denied in the last 7 days
SELECT eventtime, useridentity.arn AS principal, eventsource, eventname, errorcode, sourceipaddress
FROM retailflow_audit.cloudtrail_logs
WHERE region = '${AWS_REGION}'
  AND dt >= date_format(current_date - INTERVAL '7' DAY, '%Y/%m/%d')
  AND errorcode IN ('AccessDenied', 'AccessDeniedException', 'UnauthorizedOperation', 'Client.UnauthorizedOperation')
ORDER BY eventtime DESC
LIMIT 50;

-- S3 bucket policy, ACL and encryption changes
SELECT eventtime, useridentity.arn AS principal, eventname,
       json_extract_scalar(requestparameters, '$.bucketName') AS bucket
FROM retailflow_audit.cloudtrail_logs
WHERE region = '${AWS_REGION}'
  AND dt >= date_format(current_date - INTERVAL '30' DAY, '%Y/%m/%d')
  AND eventsource = 's3.amazonaws.com'
  AND eventname IN ('PutBucketPolicy', 'DeleteBucketPolicy', 'PutBucketAcl', 'PutPublicAccessBlock', 'DeletePublicAccessBlock', 'PutBucketEncryption', 'DeleteBucketEncryption')
ORDER BY eventtime DESC;

-- KMS key deletion or policy changes
SELECT eventtime, useridentity.arn AS principal, eventname,
       json_extract_scalar(requestparameters, '$.keyId') AS key_id
FROM retailflow_audit.cloudtrail_logs
WHERE region = '${AWS_REGION}'
  AND dt >= date_format(current_date - INTERVAL '30' DAY, '%Y/%m/%d')
  AND eventsource = 'kms.amazonaws.com'
  AND eventname IN ('ScheduleKeyDeletion', 'DisableKey', 'PutKeyPolicy', 'CancelKeyDeletion')
ORDER BY eventtime DESC;

-- Glue jobs, crawlers and tables changed or deleted
SELECT eventtime, useridentity.arn AS principal, eventname,
       json_extract_scalar(requestparameters, '$.name') AS job_or_crawler
FROM retailflow_audit.cloudtrail_logs
WHERE region = '${AWS_REGION}'
  AND dt >= date_format(current_date - INTERVAL '7' DAY, '%Y/%m/%d')
  AND eventsource = 'glue.amazonaws.com'
  AND eventname IN ('UpdateJob', 'DeleteJob', 'UpdateCrawler', 'DeleteTable', 'UpdateTable', 'DeleteDatabase')
ORDER BY eventtime DESC;

-- Lake Formation grants and revokes
SELECT eventtime, useridentity.arn AS principal, eventname,
       json_extract_scalar(requestparameters, '$.principal.dataLakePrincipalIdentifier') AS grantee,
       requestparameters
FROM retailflow_audit.cloudtrail_logs
WHERE region = '${AWS_REGION}'
  AND dt >= date_format(current_date - INTERVAL '30' DAY, '%Y/%m/%d')
  AND eventsource = 'lakeformation.amazonaws.com'
  AND eventname IN ('GrantPermissions', 'RevokePermissions', 'BatchGrantPermissions', 'BatchRevokePermissions', 'PutDataLakeSettings')
ORDER BY eventtime DESC;

-- Busiest callers today
SELECT useridentity.arn AS principal, eventsource, count(*) AS calls,
       count_if(errorcode IS NOT NULL) AS errors
FROM retailflow_audit.cloudtrail_logs
WHERE region = '${AWS_REGION}'
  AND dt = date_format(current_date, '%Y/%m/%d')
GROUP BY 1, 2
ORDER BY calls DESC
LIMIT 25;
