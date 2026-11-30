Upload products.csv to experiments/products.csv, change one line locally, upload again.

aws s3 cp "D:\Workspace\aws.data-engineering\data\sample\products\products.csv" s3://retailflow-325054522164-raw/experiments/products.csv


Delete experiments/products.csv.

aws s3 rm s3://retailflow-325054522164-raw/experiments/products.csv


Restore it (the version before the change) without re-uploading from disk.

aws s3api list-object-versions --bucket retailflow-325054522164-raw --prefix "s3://retailflow-325054522164-raw/experiments/products.csv"


aws s3api delete-object --bucket retailflow-325054522164-raw --key s3://retailflow-325054522164-raw/experiments/products.csv --version-id "SSb6EQlDR9Cm1Ajvv4rog0UNPjeapZTw"