from botocore.exceptions import ClientError

from app.services.storage import StorageService


class _FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **kwargs):
        self.kwargs = kwargs
        return iter(self._pages)


class _FakeS3Client:
    """Records delete calls; optionally pretends version listing is forbidden."""

    def __init__(self, pages=None, list_error=None):
        self._pages = pages or []
        self._list_error = list_error
        self.deleted: list[dict] = []

    def get_paginator(self, name):
        assert name == "list_object_versions"
        if self._list_error:
            raise self._list_error
        return _FakePaginator(self._pages)

    def delete_object(self, **params):
        self.deleted.append(params)


def _service(client) -> StorageService:
    service = StorageService.__new__(StorageService)  # skip real boto3 / network setup
    service._client = client
    service._bucket = "bucket"
    return service


def test_delete_removes_every_version_and_marker_of_the_exact_key():
    key = "org/1/audio/abc"
    client = _FakeS3Client(
        pages=[
            {
                "Versions": [
                    {"Key": key, "VersionId": "v2"},
                    {"Key": key, "VersionId": "v1"},
                    {"Key": key + "-other", "VersionId": "x1"},  # prefix match, not ours
                ],
                "DeleteMarkers": [{"Key": key, "VersionId": "m1"}],
            }
        ]
    )

    _service(client).delete_object(key)

    assert sorted(p["VersionId"] for p in client.deleted) == ["m1", "v1", "v2"]
    assert all(p["Key"] == key for p in client.deleted)


def test_delete_on_unversioned_bucket_deletes_without_a_version_id():
    key = "org/1/audio/abc"
    client = _FakeS3Client(pages=[{"Versions": [{"Key": key, "VersionId": "null"}]}])

    _service(client).delete_object(key)

    assert client.deleted == [{"Bucket": "bucket", "Key": key}]


def test_delete_falls_back_to_plain_delete_when_listing_versions_is_forbidden():
    denied = ClientError({"Error": {"Code": "AccessDenied"}}, "ListObjectVersions")
    client = _FakeS3Client(list_error=denied)

    _service(client).delete_object("org/1/audio/abc")

    assert client.deleted == [{"Bucket": "bucket", "Key": "org/1/audio/abc"}]
