"""AT-26 backup and restore tests for Catalog PostgreSQL schema and product image storage."""

import asyncio
import hashlib
import io
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from test_catalog_api import (
    HEADERS_ADMIN,
    IdentityMock,
    catalog_database,  # noqa: F401
    make_valid_jpeg,
    make_valid_png,
)

from commerce_catalog.db import Base
from commerce_catalog.main import create_app
from commerce_catalog.settings import Settings


def archive_image_directory(storage_dir: Path, archive_path: Path) -> dict[str, str]:
    """Pack all product images into a tar.gz archive and return relative-path SHA-256 digests."""
    digests: dict[str, str] = {}
    with tarfile.open(archive_path, "w:gz") as tar:
        if storage_dir.exists():
            for file_path in sorted(p for p in storage_dir.rglob("*") if p.is_file()):
                rel = file_path.relative_to(storage_dir).as_posix()
                digests[rel] = hashlib.sha256(file_path.read_bytes()).hexdigest()
                tar.add(file_path, arcname=rel)
    return digests


def restore_image_directory(archive_path: Path, target_dir: Path) -> dict[str, str]:
    """Safely extract archived product images into an empty directory and return SHA-256 digests."""
    target_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:gz") as tar:
        for member in tar.getmembers():
            normalized = Path(member.name)
            if normalized.is_absolute() or ".." in normalized.parts:
                raise ValueError(f"Unsafe path in image archive: {member.name}")
        tar.extractall(path=target_dir, filter="data")

    restored: dict[str, str] = {}
    for file_path in sorted(p for p in target_dir.rglob("*") if p.is_file()):
        rel = file_path.relative_to(target_dir).as_posix()
        restored[rel] = hashlib.sha256(file_path.read_bytes()).hexdigest()
    return restored


def test_image_storage_archive_and_restore_preserves_exact_bytes(tmp_path: Path) -> None:
    storage_dir = tmp_path / "storage"
    product_id = uuid4()
    product_dir = storage_dir / str(product_id)
    product_dir.mkdir(parents=True)

    png_file = product_dir / f"{uuid4()}.png"
    jpg_file = product_dir / f"{uuid4()}.jpg"
    png_bytes = make_valid_png(4, 4)
    jpg_bytes = make_valid_jpeg(6, 6)
    png_file.write_bytes(png_bytes)
    jpg_file.write_bytes(jpg_bytes)

    archive_path = tmp_path / "catalog-images.tar.gz"
    before_digests = archive_image_directory(storage_dir, archive_path)
    assert len(before_digests) == 2

    shutil.rmtree(storage_dir)
    assert not storage_dir.exists()

    after_digests = restore_image_directory(archive_path, storage_dir)
    assert after_digests == before_digests
    assert png_file.read_bytes() == png_bytes
    assert jpg_file.read_bytes() == jpg_bytes


def test_image_storage_restore_rejects_traversal_entries(tmp_path: Path) -> None:
    bad_archive = tmp_path / "unsafe.tar.gz"
    with tarfile.open(bad_archive, "w:gz") as tar:
        info = tarfile.TarInfo(name="../escape.png")
        payload = make_valid_png()
        info.size = len(payload)
        tar.addfile(info, io.BytesIO(payload))

    with pytest.raises(ValueError, match="Unsafe path"):
        restore_image_directory(bad_archive, tmp_path / "restored")


@pytest.mark.integration
def test_catalog_backup_restore_preserves_products_slugs_and_images(
    catalog_database: dict[str, Any],  # noqa: F811
    postgres_test: dict[str, Any],
    tmp_path: Path,
) -> None:
    container = postgres_test["container"]
    assert container.startswith("commerce-db-test-")

    storage_dir = tmp_path / "catalog-storage"
    archive_path = tmp_path / "catalog-images.tar.gz"
    settings = Settings(
        _env_file=None,
        database_enabled=True,
        db_ssl_mode="disable",
        database_url=SecretStr(catalog_database["runtime_url"]),
        catalog_storage_dir=storage_dir,
        catalog_service_token=SecretStr("catalog-internal-secret"),
    )
    app = create_app(settings, transport=httpx.MockTransport(IdentityMock()))
    tag = uuid4().hex[:6]
    png_bytes = make_valid_png(4, 4)

    with TestClient(app) as client:
        category = client.post(
            "/api/v1/admin/categories",
            json={"name": "Backup Test", "slug": f"backup-cat-{tag}"},
            headers=HEADERS_ADMIN,
        )
        assert category.status_code == 201, category.text
        category_id = category.json()["id"]

        old_slug = f"backup-product-old-{tag}"
        new_slug = f"backup-product-new-{tag}"
        product = client.post(
            "/api/v1/admin/products",
            json={
                "sku": f"BKP-{tag.upper()}",
                "slug": old_slug,
                "name": "Sản phẩm kiểm thử sao lưu",
                "categoryId": category_id,
                "description": "Dữ liệu kiểm tra AT-26",
                "priceAmount": "1490000",
                "currency": "VND",
                "status": "ACTIVE",
                "specifications": {"Kết nối": "USB-C"},
            },
            headers=HEADERS_ADMIN,
        )
        assert product.status_code == 201, product.text
        product_id = product.json()["id"]

        renamed = client.patch(
            f"/api/v1/admin/products/{product_id}",
            json={"expectedVersion": 0, "slug": new_slug},
            headers=HEADERS_ADMIN,
        )
        assert renamed.status_code == 200, renamed.text

        uploaded = client.post(
            f"/api/v1/admin/products/{product_id}/images",
            files={"file": ("photo.png", io.BytesIO(png_bytes), "image/png")},
            headers=HEADERS_ADMIN,
        )
        assert uploaded.status_code == 201, uploaded.text
        image_url = uploaded.json()["url"]

    # 1. Back up the catalog schema and image storage directory.
    db_backup = subprocess.run(
        [
            "docker",
            "exec",
            container,
            "pg_dump",
            "-U",
            "postgres",
            "-d",
            "commerce_test",
            "--format=custom",
            "--data-only",
            "--schema=commerce_catalog",
            "--exclude-table=commerce_catalog.alembic_version",
        ],
        capture_output=True,
        timeout=30,
        check=True,
    ).stdout
    assert len(db_backup) > 100
    before_digests = archive_image_directory(storage_dir, archive_path)
    assert len(before_digests) == 1

    # 2. Wipe database tables and delete stored images.
    async def empty_catalog_tables() -> None:
        admin = create_async_engine(postgres_test["admin_url"], hide_parameters=True)
        try:
            async with admin.begin() as conn:
                tables = ", ".join(
                    f'commerce_catalog."{t.name}"' for t in Base.metadata.sorted_tables
                )
                await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
        finally:
            await admin.dispose()

    asyncio.run(empty_catalog_tables())
    shutil.rmtree(storage_dir)
    assert not storage_dir.exists()

    # 3. Restore schema data and product images.
    restored = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            container,
            "pg_restore",
            "-U",
            "postgres",
            "-d",
            "commerce_test",
            "--data-only",
            "--disable-triggers",
            "--no-owner",
            "--exit-on-error",
        ],
        input=db_backup,
        capture_output=True,
        timeout=30,
    )
    assert restored.returncode == 0, restored.stderr.decode(errors="replace")
    after_digests = restore_image_directory(archive_path, storage_dir)
    assert after_digests == before_digests

    # 4. Verify product, old/new slug resolution, and binary image bytes after restore.
    with TestClient(app) as client:
        by_id = client.get(f"/api/v1/products/{product_id}")
        assert by_id.status_code == 200
        assert by_id.json()["slug"] == new_slug
        assert by_id.json()["priceAmount"] == "1490000"
        assert len(by_id.json()["images"]) == 1

        by_old_slug = client.get(f"/api/v1/products/by-slug/{old_slug}")
        assert by_old_slug.status_code == 200
        assert by_old_slug.json()["id"] == product_id
        assert by_old_slug.json()["slug"] == new_slug

        img_response = client.get(image_url)
        assert img_response.status_code == 200
        assert img_response.headers["content-type"].startswith("image/png")
        assert img_response.content == png_bytes
