import mimetypes
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from quizgecko.core.config import settings

# head_bucket answers 404 when the bucket is not there. Any other code means
# something else is wrong -- 403 is a bad key, not a missing bucket -- and
# creating a bucket in response would bury the real cause.
BUCKET_MISSING = {"404", "NoSuchBucket"}


def get_client():
    # An empty setting becomes None, which means "boto3's own default".
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,
        aws_access_key_id=settings.s3_access_key or None,
        aws_secret_access_key=settings.s3_secret_key or None,
        region_name=settings.s3_region or None,
    )


def save_file(key: str, path: Path) -> None:
    """Upload one file. Creates the bucket on the first upload."""
    client = get_client()
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except ClientError as error:
        if error.response["Error"]["Code"] not in BUCKET_MISSING:
            raise  # a refused request, not a missing bucket
        client.create_bucket(Bucket=settings.s3_bucket)

    # Without this every object is application/octet-stream, so a browser
    # downloads the file instead of showing it when the key is served back.
    content_type, _ = mimetypes.guess_type(path.name)
    client.upload_file(
        str(path),
        settings.s3_bucket,
        key,
        ExtraArgs={"ContentType": content_type or "application/octet-stream"},
    )


def delete_files(prefix: str) -> None:
    """Delete every file whose key starts with `prefix`."""
    client = get_client()
    pages = client.get_paginator("list_objects_v2").paginate(
        Bucket=settings.s3_bucket, Prefix=prefix
    )
    try:
        for page in pages:
            for item in page.get("Contents", []):
                client.delete_object(Bucket=settings.s3_bucket, Key=item["Key"])
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchBucket":  # nothing uploaded yet
            raise


def delete_file(key: str) -> None:
    """Delete one object. Deleting a key that is not there is not an error."""
    get_client().delete_object(Bucket=settings.s3_bucket, Key=key)


def download_url(key: str, filename: str, expires_in: int = 300) -> str:
    """A link that lets the holder fetch this one object until it expires.

    The link is signed, so it needs no credentials and grants nothing else.

    Content-Disposition is forced to attachment: an uploaded .html or .svg
    served inline would run its own script on the storage origin, with
    whatever is in that bucket. A download cannot.
    """
    return get_client().generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.s3_bucket,
            "Key": key,
            "ResponseContentDisposition": f'attachment; filename="{filename}"',
        },
        ExpiresIn=expires_in,
    )
