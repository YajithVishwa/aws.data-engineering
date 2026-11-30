# Exam Coverage Map — DEA-C01 services → where you practice them (Free plan)

☁️ AWS hands-on · 💻 Local Docker substitute (same API or same concepts) · 📘 Theory drill
**Bold** = heavily tested on the exam.

## Analytics
| Service | Mode | Phase | Substitute / how |
|---|---|---|---|
| **Amazon Athena** | ☁️ | 2, 6, 9 | — |
| **AWS Glue** (Crawlers, Catalog, ETL, Data Quality, Workflows) | ☁️ | 2, 3, 7 | — |
| AWS Glue DataBrew | ☁️ | 3 | — |
| **AWS Lake Formation** | ☁️ | 8 | — |
| **Amazon EMR** | 💻 📘 | 3 | AWS Glue 5 Docker image = same Spark; EMR architecture as theory |
| **Amazon Kinesis Data Streams** | 💻 | 5 | LocalStack — identical boto3 API |
| **Amazon Data Firehose** | 💻 | 5 | LocalStack delivery stream → S3 |
| Managed Service for Apache Flink | 💻 📘 | 5 | Spark Structured Streaming (windows, watermarks) |
| **Amazon MSK** | 💻 | 5 | Apache Kafka in Docker |
| Amazon OpenSearch Service | 📘 | 10 | (allowed, but not needed) |
| Amazon QuickSight | 💻 📘 | 10 | Streamlit dashboard over Athena |
| AWS Data Exchange | 📘 | 8 | — |

## Application integration
| Service | Mode | Phase | Substitute / how |
|---|---|---|---|
| **Amazon EventBridge** (rules, Scheduler, Pipes) | ☁️ | 1, 5, 7 | — |
| **AWS Step Functions** | ☁️ | 7 | — |
| **Amazon MWAA** | 💻 | 7 | Apache Airflow in Docker |
| Amazon SNS / Amazon SQS | ☁️ | 5, 7, 9 | — |
| Amazon AppFlow | 📘 | 4 | — |

## Compute
| Service | Mode | Phase |
|---|---|---|
| **AWS Lambda** | ☁️ | 4, 5, 7 |
| EC2 (sizing for EMR, Spot) | 📘 | 3 |

## Database & storage
| Service | Mode | Phase | Substitute / how |
|---|---|---|---|
| **Amazon S3** | ☁️ | 1 | — |
| **Amazon Redshift** (+ Spectrum, Serverless, Data API) | 💻 📘 | 6 | Postgres in Docker for SQL; Iceberg-on-S3 star schema in Athena; Redshift design as theory |
| Amazon RDS / Aurora | ☁️ / 📘 | 4 | RDS PostgreSQL micro |
| **Amazon DynamoDB** (+ Streams) | ☁️ | 4, 5 | — |
| Open table formats (**Iceberg**) | ☁️ | 2, 6 | Athena Iceberg tables |
| DocumentDB, Neptune, Keyspaces, MemoryDB, Timestream | 📘 | 4 | — |

## Migration & transfer
| Service | Mode | Phase | Substitute / how |
|---|---|---|---|
| **AWS DMS** (+ SCT) | 📘 | 4 | Glue JDBC watermark extraction shows the same full-load + incremental idea |
| AWS DataSync, Transfer Family, Snow Family | 📘 | 4 | — |

## Security, identity & governance
| Service | Mode | Phase | Substitute / how |
|---|---|---|---|
| **IAM** (roles, policies, SCPs) | ☁️ | 0, 8 | You already met an SCP deny! |
| **AWS KMS** | ☁️ | 8 | — |
| Secrets Manager / SSM Parameter Store | ☁️ | 4 | — |
| Amazon Macie | 📘 | 8 | Glue "Detect sensitive data" transform |
| **AWS CloudTrail** | ☁️ | 0, 9 | — |
| AWS Config, Audit Manager | 📘 | 8 | — |
| VPC endpoints, security groups | ☁️ | 4, 8 | — |

## Management, monitoring & DevOps
| Service | Mode | Phase |
|---|---|---|
| **Amazon CloudWatch** | ☁️ | 9 |
| AWS CloudFormation / SAM | ☁️ | every phase, 10 |
| CodeBuild / CodePipeline | ☁️ | 10 |
| AWS CDK | 📘 | 10 |
| AWS Budgets / Cost Explorer / Cost Anomaly Detection | ☁️ | 0 |

## Key concept checklist
- [ ] Batch vs streaming vs micro-batch; when to use each
- [ ] File formats: CSV, JSON, Avro, Parquet, ORC; compression codecs
- [ ] Partitioning, bucketing, small-files compaction
- [ ] Data lake vs warehouse vs lakehouse; open table formats (Iceberg, Hudi, Delta)
- [ ] Schema evolution & Glue Schema Registry
- [ ] CDC & SCD Type 1/2
- [ ] Idempotent pipelines, retries, DLQs, backfills
- [ ] Data lineage, data quality dimensions, data catalogs
- [ ] Encryption at rest/in transit, masking, tokenization, anonymization
- [ ] Cost optimization for each storage/compute choice
