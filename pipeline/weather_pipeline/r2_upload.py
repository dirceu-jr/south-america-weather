"""Cloudflare R2 uploader with immutable caching headers and old-run pruning."""

from __future__ import annotations

import logging
import os
from pathlib import Path

LOGGER = logging.getLogger(__name__)


def upload_directory_to_r2(
    output_dir: Path,
    bucket_name: str,
    model_id: str = "ecmwf-ifs",
    keep_runs: int = 5,
) -> int:
    """Upload generated forecast binaries and manifest to Cloudflare R2.

    Expects environment variables:
      - R2_ACCOUNT_ID
      - R2_ACCESS_KEY_ID
      - R2_SECRET_ACCESS_KEY
    """
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError("boto3 is required for R2 upload. Run `uv sync --extra r2`.") from exc

    account_id = os.environ["R2_ACCOUNT_ID"]
    access_key = os.environ["R2_ACCESS_KEY_ID"]
    secret_key = os.environ["R2_SECRET_ACCESS_KEY"]

    s3 = boto3.client(
        service_name="s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
    )

    files = sorted(p for p in output_dir.rglob("*") if p.is_file())
    # Upload immutable run binaries BEFORE updating latest/manifest.json for atomic cutover
    manifest_files = [p for p in files if p.name == "manifest.json"]
    data_files = [p for p in files if p.name != "manifest.json"]

    uploaded = 0
    for path in data_files + manifest_files:
        key = path.relative_to(output_dir).as_posix()
        is_manifest = path.name == "manifest.json"
        content_type = "application/json; charset=utf-8" if is_manifest else "application/octet-stream"
        cache_control = (
            "public, max-age=300, stale-while-revalidate=3600"
            if is_manifest
            else "public, max-age=31536000, immutable"
        )
        LOGGER.info("Uploading %s (%d bytes)", key, path.stat().st_size)
        s3.put_object(
            Bucket=bucket_name,
            Key=key,
            Body=path.read_bytes(),
            ContentType=content_type,
            CacheControl=cache_control,
        )
        uploaded += 1

    _prune_old_runs(s3, bucket_name, model_id=model_id, keep_runs=keep_runs)
    return uploaded


def _prune_old_runs(s3, bucket_name: str, model_id: str, keep_runs: int) -> None:
    """Keep only the most recent `keep_runs` run directories in R2."""
    prefix = f"runs/{model_id}/"
    paginator = s3.get_paginator("list_objects_v2")
    run_keys: dict[str, list[str]] = {}

    for page in paginator.paginate(Bucket=bucket_name, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            parts = key.split("/")
            if len(parts) >= 3:
                run_id = parts[2]
                run_keys.setdefault(run_id, []).append(key)

    sorted_runs = sorted(run_keys.keys(), reverse=True)
    stale_runs = sorted_runs[keep_runs:]
    for run_id in stale_runs:
        keys = run_keys[run_id]
        LOGGER.info("Pruning stale R2 run %s (%d objects)", run_id, len(keys))
        for i in range(0, len(keys), 1000):
            batch = [{"Key": k} for k in keys[i : i + 1000]]
            s3.delete_objects(Bucket=bucket_name, Delete={"Objects": batch})
