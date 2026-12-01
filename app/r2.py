"""Cliente S3 (boto3) para o Cloudflare R2."""

import boto3
from botocore.config import Config as BotoConfig


def build_client(
    endpoint_url: str, access_key: str, secret_key: str, region: str
):
    """Cria o cliente S3 apontando para o R2.

    `region_name='auto'` é obrigatório para o Cloudflare R2.
    """
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
        config=BotoConfig(signature_version="s3v4"),
    )


def upload_file(client, bucket: str, key: str, file_path: str) -> None:
    """Envia um arquivo local para o bucket na `key` indicada."""
    client.upload_file(file_path, bucket, key)
