import aioboto3
import base64
from app.core.config import settings

async def upload_to_s3(data: str | bytes, file_path: str, content_type: str = "image/png"):
    """
    Handles both Base64 strings and raw bytes for S3 uploads.
    """
    session = aioboto3.Session()
    async with session.client(
        "s3",
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_REGION
    ) as s3:

        if isinstance(data, str):
            file_bytes = base64.b64decode(data)
        else:
            file_bytes = data

        await s3.put_object(
            Bucket=settings.S3_BUCKET_NAME,
            Key=file_path,
            Body=file_bytes,
            ContentType=content_type
        )

        return f"https://{settings.S3_BUCKET_NAME}.s3.amazonaws.com/{file_path}"


async def download_from_s3(file_key: str) -> bytes:
    """
    Download a file from S3 by its key.

    Args:
        file_key: S3 object key (e.g., 'assets/default_music.mp3')

    Returns:
        File contents as bytes
    """
    session = aioboto3.Session()
    async with session.client(
        "s3",
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_REGION
    ) as s3:
        response = await s3.get_object(
            Bucket=settings.S3_BUCKET_NAME,
            Key=file_key
        )
        return await response['Body'].read()


def extract_s3_key_from_url(s3_url: str) -> str:
    """
    Extract S3 key from a full S3 URL.

    Args:
        s3_url: Full S3 URL (e.g., 'https://bucket.s3.amazonaws.com/jobs/123/video.mp4')

    Returns:
        S3 key (e.g., 'jobs/123/video.mp4')
    """
    # Handle both formats:
    # https://bucket.s3.amazonaws.com/key
    # https://s3.region.amazonaws.com/bucket/key
    prefix = f"https://{settings.S3_BUCKET_NAME}.s3.amazonaws.com/"
    if s3_url.startswith(prefix):
        return s3_url[len(prefix):]

    # Fallback: extract everything after the domain
    from urllib.parse import urlparse
    parsed = urlparse(s3_url)
    return parsed.path.lstrip('/')