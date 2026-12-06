"""NevonProjects features: password-protected persona view and the recommendations text file."""
import pytest

from activity.models import ActivityLog
from conftest import HIGH_INPUT, PASSWORD
from files.models import ProtectedFile


@pytest.mark.django_db
def test_persona_view_needs_the_password_and_is_audited(user_client, user, active_model):
    wrong = user_client.post("/api/personas/reveal/", {"cluster_id": 2, "password": "nope"}, format="json")
    assert wrong.status_code == 403 and wrong.json()["error_code"] == "STEP_UP_FAILED"
    assert ActivityLog.objects.filter(user=user, action="LOGIN_FAILED").count() == 1  # counts toward lockout

    res = user_client.post("/api/personas/reveal/", {"cluster_id": 2, "password": PASSWORD}, format="json")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["persona"]["label"] == "High Spender" and data["your_predictions_in_cluster"] == 0
    assert ActivityLog.objects.filter(user=user, action="PERSONA_VIEW").exists()

    missing = user_client.post("/api/personas/reveal/", {"cluster_id": 9, "password": PASSWORD}, format="json")
    assert missing.status_code == 404


@pytest.mark.django_db
def test_five_wrong_persona_passwords_lock_the_account(user_client, user, active_model):
    for _ in range(5):
        user_client.post("/api/personas/reveal/", {"cluster_id": 0, "password": "guess"}, format="json")
    user.refresh_from_db()
    assert user.is_locked


@pytest.mark.django_db
def test_recommendations_text_file_download_and_save(user_client, user, active_model, settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path
    pred = user_client.post("/api/predictions/", HIGH_INPUT, format="json").json()["data"]

    res = user_client.get(f"/api/predictions/{pred['id']}/recommendations-file/")
    assert res.status_code == 200 and res["Content-Type"].startswith("text/plain")
    text = res.content.decode()
    assert "PERSONA RECOMMENDATIONS" in text and "High Spender" in text and "Cluster            : 2" in text
    assert ActivityLog.objects.filter(user=user, action="DATA_EXPORT").exists()

    saved = user_client.post(f"/api/predictions/{pred['id']}/recommendations-file/", {"sensitivity": "INTERNAL"},
                             format="json")
    assert saved.status_code == 201
    f = ProtectedFile.objects.get(owner=user)
    assert f.encryption == "AES-256-GCM" and f.extension == ".txt"
    download = user_client.get(f"/api/files/{f.pk}/download/")
    assert b"PERSONA RECOMMENDATIONS" in b"".join(download.streaming_content)


@pytest.mark.django_db
def test_cannot_save_someone_elses_recommendations(admin_client, user_client, active_model, settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path
    pred = user_client.post("/api/predictions/", HIGH_INPUT, format="json").json()["data"]
    assert admin_client.get(f"/api/predictions/{pred['id']}/recommendations-file/").status_code == 200
    assert admin_client.post(f"/api/predictions/{pred['id']}/recommendations-file/").status_code == 403
