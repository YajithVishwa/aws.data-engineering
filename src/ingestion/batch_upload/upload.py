import os
from dotenv import load_dotenv
import argparse
import boto3
from boto3.s3.transfer import TransferConfig
from file_metric import get_local_sha256_b64, is_same_checksum
from upload_tracker import UploadProgressTracker
from datetime import datetime
from pathlib import Path
import sys

env_path = os.path.normpath(os.path.join(os.path.abspath(__file__), '..', '..', '..', '..', 'config', 'project.env'))

load_dotenv(dotenv_path=env_path)

parser = argparse.ArgumentParser(description='Batch upload files to the ingestion service.')

parser.add_argument('--dry-run', action='store_true', help='Perform a dry run without actually uploading files.')
args = parser.parse_args()

config = TransferConfig(
    multipart_threshold=5 * (1024 ** 3),
    max_concurrency=10,
    multipart_chunksize=16 * 1024 * 1024,
    use_threads=True,
)

s3 = boto3.client("s3")

bucket_name = os.getenv('RAW_BUCKET')

data_files_folder = os.path.normpath(os.path.join(os.path.abspath(__file__), '..', '..', '..', '..', 'data', 'sample'))

today_date = datetime.now().strftime('%Y-%m-%d')

files_list = []

for folders in os.listdir(data_files_folder):
    if not os.path.isdir(os.path.join(data_files_folder, folders)):
        continue
    folder_path = os.path.join(data_files_folder, folders)
    for file_name in os.listdir(folder_path):
        if '.git' in file_name or '.DS_Store' in file_name:
            continue
        files_list.append(os.path.join(folder_path, file_name))

def upload_file(file_path, s3_path):
    try:
        checksum = get_local_sha256_b64(file_path)
        extension = Path(file_path).suffix
        if not is_same_checksum(s3_client=s3, bucket=bucket_name, key=s3_path, local_checksum=checksum):
            tracker = UploadProgressTracker(file_path)
            s3.upload_file(
                Filename=file_path,
                Bucket=bucket_name,
                Key=s3_path,
                ExtraArgs={
                    "ContentType": "text/csv" if extension == '.csv' else 'application/x-ndjson',
                    "Metadata": {"sha256": checksum},
                },
                Config=config,
                Callback=tracker
            )
            return {"status": "uploaded", **tracker.summary()}
        else:
            return {'status': 'unchanged'}
    except Exception as e:
        print(f"Error occurred while uploading {file_path}: {e}")
        return {'status': 'failed'}

error_files = False

if args.dry_run:
    print('List of Files to upload : \n')
    for _ in files_list:
        print(_)
else:
    upload_summary = {}
    for files in files_list:
        folder = files.split('\\')[-2]
        file_name = files.split('\\')[-1]
        file_date = file_name.split('.')[0].split('_')[-1] if len(file_name.split('.')[0]) > 10 or '-' in file_name.split('.')[0] else ''
        if file_date:
            if folder == 'clickstream':
                year = file_date.split('-')[0]
                month = file_date.split('-')[1]
                day = file_date.split('-')[2]
                s3_upload_path = f'clickstream/year={year}/month={month}/day={day}/{file_name}'
            else:
                s3_upload_path = f'{folder}/order_date={file_date}/{file_name}'
        else:
            if folder in ('customers', 'products'):
                s3_upload_path = f'{folder}/ingest_date={today_date}/{file_name}'
        upload_result = upload_file(file_path=files, s3_path=s3_upload_path)
        
        upload_summary[files] = upload_result
        if upload_result['status'] == 'failed':
            error_files = True

    print('\nUpload Summary:')
    for file, result in upload_summary.items():
        print(f'{file}: {result}')

    if error_files:
        sys.exit(1)