docker compose -f local/docker-compose.yml --profile spark run --rm glue-spark "python3 -m pytest tests/unit/test_transforms.py -q"
Container retailflow-local-glue-spark-run-560d659ef8cf Creating 
Container retailflow-local-glue-spark-run-560d659ef8cf Created 
......                                                                                                                                                  [100%]
6 passed in 20.08s

Result of DQDL:

{
	"ResultId": "dqresult-5b15caf487543638be44d6bc1df178a25c86793d",
	"ProfileId": "dqprofile-550dd560e302ffa45ec8af9fd672636669a72950",
	"Score": 0.5,
	"DataSource": {
		"GlueTable": {
			"DatabaseName": "retailflow_curated",
			"TableName": "orders",
			"CatalogId": "325054522164"
		}
	},
	"RulesetName": "retailflow-silver-orders-dq",
	"StartedOn": "2026-11-26T15:40:27.769Z",
	"CompletedOn": "2026-11-26T15:40:44.865Z",
	"RulesetEvaluationRunId": "dqrun-ead430861a13ba491243913f2276c89360f3e648",
	"RuleResults": [
		{
			"Name": "Rule_1",
			"Description": "IsComplete \"order_id\"",
			"Result": "PASS",
			"EvaluatedMetrics": {
				"Column.order_id.Completeness": 1
			}
		},
		{
			"Name": "Rule_2",
			"Description": "ColumnDataType \"order_date\" = \"STRING\"",
			"EvaluationMessage": "Rule (or nested rule) not supported due to: Unrecognized type",
			"Result": "FAIL",
			"EvaluatedMetrics": {}
		},
		{
			"Name": "Rule_3",
			"Description": "IsUnique \"order_id\"",
			"Result": "PASS",
			"EvaluatedMetrics": {
				"Column.order_id.Uniqueness": 1
			}
		},
		{
			"Name": "Rule_4",
			"Description": "ColumnValues \"total_amount\" between 0.01 and 100000.00",
			"EvaluationMessage": "Input data does not include column total_amount!\nInput data does not include column total_amount!\nValue: NULL does not meet the constraint requirement!",
			"Result": "FAIL",
			"EvaluatedMetrics": {}
		},
		{
			"Name": "Rule_5",
			"Description": "ColumnValues \"status\" in [\"PENDING\",\"CONFIRMED\",\"SHIPPED\",\"DELIVERED\",\"CANCELLED\",\"RETURNED\"]",
			"EvaluationMessage": "Value: 0.8994559126199744 does not meet the constraint requirement!",
			"Result": "FAIL",
			"EvaluatedMetrics": {
				"Column.status.ColumnValues.Compliance": 0.8994559126199744
			}
		},
		{
			"Name": "Rule_6",
			"Description": "ColumnValues \"currency\" in [\"USD\",\"EUR\",\"GBP\",\"INR\",\"CAD\"]",
			"EvaluationMessage": "Value: 0.0 does not meet the constraint requirement!",
			"Result": "FAIL",
			"EvaluatedMetrics": {
				"Column.currency.ColumnValues.Compliance": 0
			}
		},
		{
			"Name": "Rule_7",
			"Description": "RowCount between 1 and 50000",
			"Result": "PASS",
			"EvaluatedMetrics": {
				"Dataset.*.RowCount": 49073
			}
		},
		{
			"Name": "Rule_8",
			"Description": "ColumnValues \"payment_method\" in [\"paypal\",\"upi\",\"afterpay\",\"card\"]",
			"Result": "PASS",
			"EvaluatedMetrics": {
				"Column.payment_method.ColumnValues.Compliance": 1
			}
		}
	]
}

DPUs and worker types (G.025X, G.1X, G.2X, G.4X/8X, Z.2X); the Flex execution class: when to use it and the trade-off.

Flex Execution Class 34% discount

G.025X - Low volume Spark Streaming Job

G.1X - Standard ETL Job with transformation and small join

G.2X - Memory Intensive ETL Jobs

G.4X/8X - Heavy Tranformation with huge dataset

Z.2X - AWS Glue for Ray jobs 

Job bookmarks: how do they track state for S3 and for JDBC sources? Limitations, and how to reset or rewind.

Bookmarks reads files names, checksums or file dates
JDBC column values are loaded to bookmark, so only new records value will be loaded. 

Limitation - late arriving records wont get considered
Use --reset-bookmark clause in cli command to reset

DynamicFrame vs DataFrame; resolveChoice, relationalize, ApplyMapping, and when to convert between them.

resolveChoice - resolves ambiguous fields
relationalize - unpacks or flattern array
ApplyMapping - Renames, casts, restructures path

push_down_predicate vs catalogPartitionPredicate, and how partition pruning reaches Glue.


push_down_predicate filters partitions on the client side after listing all catalog partitions

catalogPartitionPredicate performs server-side partition pruning using a Glue Data Catalog partition index

The small-files problem in Glue: groupFiles/groupSize, and coalesce vs repartition before writing.

Small file create many tasks in spark, it will take more time and create overhead for master to give split task to executors. groupFiles or groupSize creates less files based on files number mentioned.

coalesce reduce partition count.
reparition can reduce or increase parition count.

Glue vs EMR vs Lambda vs Athena CTAS: pick one for 4 different scenarios and justify it.

Glue - Serverless Spark ETL Job Engine, supports database with external tables.
EMR - IAAS spark or Hadoop cluster.
Lambda - Serverless function event
Athena CTAS - Create Table with Select and store metadata in glue catalog, table data lies in S3.

EMR theory (the Free plan blocks it): primary/core/task nodes, which can be Spot, EMRFS vs HDFS, EMR Serverless, EMR on EKS, transient vs long-running clusters.

Primary Node - cluster coordination, track jobs, monitor health of cluster.
Core Node - MapReduce Task, Spark Executor
Task Node - Runs parallel compute tasks

Spot - AWS gives discount for node, Task Nodes are spot nodes.

EMRFS - EMR with File System. write hadoop data on S3.
HDFS - Data is ephemeral, stores on cluster instance disk.

EMR Serverless - runs on aws serverless cluster, no need to manage cluster.
EMR on EKS - Runs EMR on kubernetes cluster

Transient - Runs cluster only for specific job, once failed or succeded. it will terminate
Long Running - Runs even though job fails or succeed

Glue Data Quality vs Deequ; what DQDL is; how to stop a pipeline on a failed rule.

Glue Data Quality - Runs on demand or on schedule. built in on glue tables
Deequ - Open source quality check

DQDL is aws glue data quality check rules.
In glue job, EvaluateDataQuality function call and check for failed rules.
On console there is option to fail the job.

DataBrew: what it's for, recipes vs profile jobs, who it targets.

Databrew is data cleaning tool.
recipes - step by step instructions
profile - data inspection

Data analyst or business analysts are target.

Writing to the catalog from a job (enableUpdateCatalog, partitionKeys); schema evolution of silver tables.

enableUpdateCatalog - creates or update table schema. schema evolution happens if new column detected
partitionKeys - partition columns list to partition the data on s3