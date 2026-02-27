#!/usr/bin/env python3
"""
Upload default audio file to S3.
Run from project root: python scripts/upload_default_audio.py
"""
import boto3
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# S3 Configuration
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION")
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")

# File paths
LOCAL_FILE = "resource/example_music.mp3"
S3_KEY = "assets/default_music.mp3"

def upload():
    if not all([AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, S3_BUCKET_NAME]):
        print("Error: Missing AWS credentials in .env file")
        print("Required: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, S3_BUCKET_NAME")
        return False

    if not os.path.exists(LOCAL_FILE):
        print(f"Error: File not found: {LOCAL_FILE}")
        return False

    print(f"Uploading {LOCAL_FILE} to s3://{S3_BUCKET_NAME}/{S3_KEY}...")

    s3 = boto3.client(
        "s3",
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        region_name=AWS_REGION
    )

    s3.upload_file(
        LOCAL_FILE,
        S3_BUCKET_NAME,
        S3_KEY,
        ExtraArgs={"ContentType": "audio/mpeg"}
    )

    url = f"https://{S3_BUCKET_NAME}.s3.amazonaws.com/{S3_KEY}"
    print(f"Upload complete: {url}")
    return True

if __name__ == "__main__":
    upload()
