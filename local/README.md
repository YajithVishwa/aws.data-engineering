# Local stack (Docker)

Free-plan substitutes for blocked AWS services. Requires **Docker Desktop running**.

| Profile | Containers | Replaces | Used in |
|---|---|---|---|
| `streaming` | LocalStack (`:4566`), Kafka (`:9092`) | Kinesis Data Streams, Firehose, MSK | Phase 5 |
| `warehouse` | Postgres 16 (`:5432`, db `retailflow_dw`) | Redshift SQL practice | Phase 6 |
| `spark` | AWS Glue 5 image (PySpark + Glue libs), Spark UI (`:4040`) | EMR / local Glue dev | Phases 3, 5 |
| (later) `airflow` | Airflow | MWAA | Phase 7 |

```powershell
docker compose -f local/docker-compose.yml --profile streaming up -d
```

```powershell
docker compose -f local/docker-compose.yml down
```

## Talking to LocalStack with boto3
Same code as real AWS, plus an endpoint and dummy credentials:

```python
import boto3
kinesis = boto3.client("kinesis", endpoint_url="http://localhost:4566",
                       region_name="ap-southeast-2",
                       aws_access_key_id="test", aws_secret_access_key="test")
```

Never point LocalStack code at your real account, and never put real credentials in it.

## Notes
- LocalStack may ask for a free account token on newer versions — put `LOCALSTACK_AUTH_TOKEN=...` in `local/.env` (git-ignored).
- The Glue image mounts your `~/.aws` read-only so Glue code can read the real S3 lake.
  `aws login` sessions may not be readable inside the container; if not, use LocalStack S3 or local files.
- RAM: streaming ≈ 2 GB, spark ≈ 4 GB, warehouse ≈ 0.5 GB.
