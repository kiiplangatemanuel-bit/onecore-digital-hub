from types import SimpleNamespace

import pytest
from fastapi import HTTPException


class _Query:
    def __init__(self, first=None):
        self.value = first
    def filter_by(self, **kwargs):
        if self.value is not None and any(getattr(self.value, key, None) != value for key, value in kwargs.items()):
            self.value = None
        return self
    def with_for_update(self):
        return self
    def order_by(self, *_args):
        return self
    def first(self):
        return self.value


class _RestoreDB:
    def __init__(self, file_row, source_version, latest_version):
        self.file_row = file_row
        self.source_version = source_version
        self.latest_version = latest_version
        self.added = []
        self.committed = False
    def query(self, model):
        from app.core.platform_commerce_models import ManagedFile, ManagedFileVersion
        if model is ManagedFile:
            return _Query(self.file_row)
        if model is ManagedFileVersion:
            value = self.source_version if not any(
                getattr(x, "version_number", None) == self.latest_version.version_number + 1
                for x in self.added
            ) else self.latest_version
            # The first version query selects the requested source; the ordered
            # query selects the latest version used to allocate the next number.
            return _SequencedQuery(self, value)
        raise AssertionError(model)
    def add(self, row):
        self.added.append(row)
    def commit(self):
        self.committed = True
    def rollback(self):
        self.committed = False
    def refresh(self, _row):
        pass


class _SequencedQuery:
    def __init__(self, db, value):
        self.db = db
        self.value = value
        self.ordered = False
    def filter_by(self, **kwargs):
        if "id" in kwargs:
            self.value = self.db.source_version
        if self.value is not None and any(getattr(self.value, key, None) != value for key, value in kwargs.items()):
            self.value = None
        return self
    def with_for_update(self):
        return self
    def order_by(self, *_args):
        self.ordered = True
        self.value = self.db.latest_version
        return self
    def first(self):
        return self.value


def test_document_scanner_fails_closed_when_unconfigured(monkeypatch):
    from app.core.config import settings
    from app.api import platform_commerce

    monkeypatch.setattr(settings, "support_attachment_scanning_enabled", False)
    monkeypatch.setattr(settings, "clamav_host", "")
    with pytest.raises(HTTPException) as error:
        platform_commerce._scan(b"safe test payload")
    assert error.value.status_code == 503


@pytest.mark.parametrize(
    ("scanner_reply", "expected_status"),
    [("stream: OK", None), ("stream: Eicar-Test-Signature FOUND", 422), ("stream: ERROR", 503)],
)
def test_document_scanner_accepts_only_clean_scan_result(monkeypatch, scanner_reply, expected_status):
    from app.core.config import settings
    from app.api import platform_commerce

    class FakeSocket:
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def settimeout(self, _timeout):
            pass
        def sendall(self, _data):
            pass
        def recv(self, _size):
            return scanner_reply.encode()

    monkeypatch.setattr(settings, "support_attachment_scanning_enabled", True)
    monkeypatch.setattr(settings, "clamav_host", "scanner.internal")
    monkeypatch.setattr(platform_commerce.socket, "create_connection", lambda *_args, **_kwargs: FakeSocket())
    if expected_status is None:
        assert platform_commerce._scan(b"safe test payload") is None
    else:
        with pytest.raises(HTTPException) as error:
            platform_commerce._scan(b"test payload")
        assert error.value.status_code == expected_status


def test_document_scanner_timeout_fails_closed(monkeypatch):
    from app.core.config import settings
    from app.api import platform_commerce

    monkeypatch.setattr(settings, "support_attachment_scanning_enabled", True)
    monkeypatch.setattr(settings, "clamav_host", "scanner.internal")
    def timeout(*_args, **_kwargs):
        raise OSError("scanner timeout")
    monkeypatch.setattr(platform_commerce.socket, "create_connection", timeout)
    with pytest.raises(HTTPException) as error:
        platform_commerce._scan(b"test payload")
    assert error.value.status_code == 503


def test_document_version_restore_copies_clean_source_to_new_immutable_version(monkeypatch):
    from app.api import platform_commerce

    file_row = SimpleNamespace(
        id=71, organization_id=9, deleted_at=None, is_folder=False,
        classification="internal", object_key="files/current", content_type="text/plain",
        size_bytes=12, sha256="c" * 64, scan_status="clean",
    )
    source = SimpleNamespace(
        id=22, file_id=71, organization_id=9, version_number=2, object_key="files/old-v2",
        content_type="text/plain", size_bytes=8, sha256="a" * 64, scan_status="clean",
    )
    latest = SimpleNamespace(version_number=3)
    db = _RestoreDB(file_row, source, latest)
    copied = {}
    class Storage:
        def copy_object(self, **kwargs):
            copied.update(kwargs)
        def delete_object(self, **_kwargs):
            pass
    monkeypatch.setattr(platform_commerce, "_s3", lambda: Storage())

    result = platform_commerce.restore_file_version(
        71, 22, SimpleNamespace(organization_id=9, role="org_admin"),
        SimpleNamespace(id=5), db,
    )
    created = next(x for x in db.added if getattr(x, "version_number", None) == 4)
    assert result["version_number"] == 4
    assert result["source_version_id"] == 22
    assert result["sha256"] == "a" * 64
    assert file_row.object_key == created.object_key
    assert created.object_key != source.object_key
    assert copied["CopySource"] == {"Bucket": platform_commerce.settings.s3_bucket, "Key": "files/old-v2"}
    assert db.committed is True


@pytest.mark.parametrize(
    "share",
    [
        SimpleNamespace(token_hash="expired", revoked_at=None,
                        expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc) - __import__("datetime").timedelta(minutes=1),
                        downloads=0, max_downloads=1, file_id=1, organization_id=9),
        SimpleNamespace(token_hash="revoked", revoked_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
                        expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc) + __import__("datetime").timedelta(hours=1),
                        downloads=0, max_downloads=1, file_id=1, organization_id=9),
        SimpleNamespace(token_hash="exhausted", revoked_at=None,
                        expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc) + __import__("datetime").timedelta(hours=1),
                        downloads=1, max_downloads=1, file_id=1, organization_id=9),
    ],
)
def test_document_share_access_expiry_revocation_and_download_limit_fail_closed(monkeypatch, share):
    from app.api import platform_commerce

    class Query:
        def __init__(self, value):
            self.value = value
        def filter_by(self, **kwargs):
            if kwargs.get("revoked_at", object()) is None and self.value and self.value.revoked_at is not None:
                self.value = None
            return self
        def with_for_update(self):
            return self
        def first(self):
            return self.value

    class DB:
        def execute(self, *_args, **_kwargs):
            pass
        def query(self, _model):
            return Query(share)

    monkeypatch.setattr(platform_commerce, "_s3", lambda: (_ for _ in ()).throw(
        AssertionError("Expired/revoked/exhausted share must not access object storage")
    ))
    with pytest.raises(HTTPException) as error:
        platform_commerce.download_shared_file("opaque-share-token", DB())
    assert error.value.status_code == 404


@pytest.mark.parametrize(
    ("source_tenant", "scan_status"),
    [(10, "clean"), (9, "infected"), (9, "pending")],
)
def test_document_restore_rejects_cross_tenant_or_uncleared_source(monkeypatch, source_tenant, scan_status):
    from app.api import platform_commerce

    file_row = SimpleNamespace(
        id=71, organization_id=9, deleted_at=None, is_folder=False,
        classification="internal", object_key="files/current", content_type="text/plain",
        size_bytes=12, sha256="c" * 64, scan_status="clean",
    )
    source = SimpleNamespace(
        id=22, file_id=71, organization_id=source_tenant, version_number=2,
        object_key="files/old-v2", content_type="text/plain", size_bytes=8,
        sha256="a" * 64, scan_status=scan_status,
    )
    latest = SimpleNamespace(version_number=3)
    db = _RestoreDB(file_row, source, latest)
    monkeypatch.setattr(platform_commerce, "_s3", lambda: (_ for _ in ()).throw(
        AssertionError("Rejected source version must not be copied")
    ))
    with pytest.raises(HTTPException) as error:
        platform_commerce.restore_file_version(
            71, 22, SimpleNamespace(organization_id=9, role="org_admin"),
            SimpleNamespace(id=5), db,
        )
    assert error.value.status_code == 404
    assert db.committed is False
