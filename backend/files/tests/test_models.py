import pytest

from files.models import ProtectedFile


def make(owner, name, **kw):
    return ProtectedFile.objects.create(owner=owner, original_filename=name, secure_filename=f"{name}.bin",
                                        mime_type="text/plain", extension=".txt", size_bytes=10, sha256="0" * 64,
                                        storage_path=f"x/{name}.bin", **kw)


@pytest.mark.django_db
def test_soft_deleted_files_are_hidden_by_default(user):
    make(user, "kept")
    make(user, "gone", is_deleted=True)
    assert list(ProtectedFile.objects.values_list("original_filename", flat=True)) == ["kept"]
    assert ProtectedFile.all_objects.count() == 2


@pytest.mark.django_db
def test_default_sensitivity_is_internal(user):
    assert make(user, "a").sensitivity == "INTERNAL"
