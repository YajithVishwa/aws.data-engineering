#aws cloudformation create-stack --stack-name retailflow-01-data-lake --template-body file://infrastructure/cloudformation/01-data-lake.yaml


aws cloudformation update-stack --stack-name retailflow-01-data-lake --template-body file://infrastructure/cloudformation/01-data-lake.yaml