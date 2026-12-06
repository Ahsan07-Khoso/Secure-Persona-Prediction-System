"""Multi-company isolation, company sign-up, joining, invitations and organisation policy."""
import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from activity.services import record_activity
from alerts.models import Alert
from conftest import PASSWORD
from data_protection.models import DetectionRule, SecurityEvent
from files.tests import samples
from organizations.models import Invitation, Organization


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path


@pytest.fixture
def acme(db):
    return Organization.objects.create(name="Acme", slug="acme")


@pytest.fixture
def globex(db):
    return Organization.objects.create(name="Globex", slug="globex")


@pytest.fixture
def people(django_user_model, acme, globex):
    make = django_user_model.objects.create_user
    return {
        "acme_admin": make("acme_admin", "a@acme.test", PASSWORD, role="ADMIN", organization=acme),
        "acme_user": make("acme_user", "u@acme.test", PASSWORD, organization=acme),
        "globex_admin": make("globex_admin", "a@globex.test", PASSWORD, role="ADMIN", organization=globex),
        "globex_user": make("globex_user", "u@globex.test", PASSWORD, organization=globex),
    }


def upload(user, name="plan.pdf", sensitivity="INTERNAL"):
    res = client_for(user).post("/api/files/", {"file": SimpleUploadedFile(name, samples.PDF), "sensitivity": sensitivity},
                                format="multipart")
    assert res.status_code == 201, res.json()
    return res.json()["data"]


# ---------------------------------------------------------------- isolation
@pytest.mark.django_db
def test_admins_only_see_their_own_company(people):
    record_activity("LOGIN", user=people["acme_user"], description="acme sign-in")
    record_activity("LOGIN", user=people["globex_user"], description="globex sign-in")
    acme_admin = client_for(people["acme_admin"])

    users = {u["username"] for u in acme_admin.get("/api/users/").json()["data"]["results"]}
    assert users == {"acme_admin", "acme_user"}
    logs = acme_admin.get("/api/activities/").json()["data"]["results"]
    assert {log["description"] for log in logs} >= {"acme sign-in"} and "globex sign-in" not in {l["description"] for l in logs}
    # another company's user doesn't exist for this admin
    assert acme_admin.get(f"/api/users/{people['globex_user'].pk}/").status_code == 404
    assert acme_admin.patch(f"/api/users/{people['globex_user'].pk}/", {"is_active": False}, format="json").status_code == 404


@pytest.mark.django_db
def test_files_of_another_company_are_invisible_even_to_its_admins(people):
    f = upload(people["globex_user"], "globex-plan.pdf", "PUBLIC")
    acme_admin = client_for(people["acme_admin"])
    names = [x["original_filename"] for x in acme_admin.get("/api/files/").json()["data"]["results"]]
    assert "globex-plan.pdf" not in names
    assert acme_admin.get(f"/api/files/{f['id']}/").status_code == 404
    assert acme_admin.get(f"/api/files/{f['id']}/download/").status_code == 404
    # ...while the owner's own admin sees and can open it
    assert client_for(people["globex_admin"]).get(f"/api/files/{f['id']}/download/").status_code == 200


@pytest.mark.django_db
def test_security_events_and_alerts_are_scoped_and_alert_emails_go_to_that_company_only(people):
    from data_protection import engine
    from django.test import RequestFactory

    for _ in range(5):
        r = RequestFactory().post("/api/auth/login/", REMOTE_ADDR="198.51.100.9")
        log = record_activity("LOGIN_FAILED", request=r, user=people["globex_user"], status_code=401)
        engine.on_failed_login(r, user=people["globex_user"], activity=log)
    alert = Alert.objects.get()
    assert alert.organization_id == people["globex_user"].organization_id
    assert SecurityEvent.objects.get().organization_id == alert.organization_id
    assert client_for(people["acme_admin"]).get("/api/alerts/").json()["data"]["count"] == 0
    assert client_for(people["globex_admin"]).get("/api/alerts/").json()["data"]["count"] == 1
    alert_mail = [m for m in mail.outbox if "[HIGH]" in m.subject]
    assert [m.to for m in alert_mail] == [["a@globex.test"]]  # not Acme's admin


@pytest.mark.django_db
def test_rule_changes_are_copy_on_write_per_company(people):
    acme_admin = client_for(people["acme_admin"])
    default = DetectionRule.objects.get(code="EXCESSIVE_DOWNLOADS", organization__isnull=True)
    res = acme_admin.patch(f"/api/security/rules/{default.pk}/", {"threshold": 3}, format="json")
    assert res.status_code == 200 and res.json()["data"]["scope"] == "ORGANIZATION"
    default.refresh_from_db()
    assert default.threshold == 10  # the platform default and Globex are unaffected
    rules = {r["code"]: r for r in client_for(people["globex_admin"]).get("/api/security/rules/").json()["data"]}
    assert rules["EXCESSIVE_DOWNLOADS"]["threshold"] == 10
    rules = {r["code"]: r for r in acme_admin.get("/api/security/rules/").json()["data"]}
    assert rules["EXCESSIVE_DOWNLOADS"]["threshold"] == 3

    from data_protection.engine import get_rule
    assert get_rule("EXCESSIVE_DOWNLOADS", people["acme_user"]).threshold == 3
    assert get_rule("EXCESSIVE_DOWNLOADS", people["globex_user"]).threshold == 10


@pytest.mark.django_db
def test_company_admins_cannot_change_the_shared_persona_model(people, model_version):
    label = model_version.labels.first()
    res = client_for(people["acme_admin"]).patch(f"/api/personas/labels/{label.pk}/", {"label": "Renamed"}, format="json")
    assert res.status_code == 403


# ---------------------------------------------------------------- joining
@pytest.mark.django_db
def test_company_signup_creates_org_and_admin_and_sends_verification(api_client):
    res = api_client.post("/api/organizations/signup/", {
        "organization_name": "Initech", "first_name": "Bill", "last_name": "Lumbergh", "username": "bill",
        "email": "bill@initech.test", "age": 45, "gender": "MALE", "password": PASSWORD, "confirm_password": PASSWORD,
    }, format="json")
    assert res.status_code == 201, res.json()
    org = Organization.objects.get(name="Initech")
    owner = org.members.get()
    assert owner.role == "ADMIN" and org.created_by == owner and not owner.email_verified
    assert any("Confirm your email" in m.subject for m in mail.outbox)


@pytest.mark.django_db
def test_joining_with_invite_code_and_rejecting_bad_codes(api_client, acme, settings):
    settings.SIGNUP_REQUIRES_ORGANIZATION = True
    base = {"first_name": "New", "last_name": "Person", "age": 30, "gender": "FEMALE", "password": PASSWORD,
            "confirm_password": PASSWORD}
    bad = api_client.post("/api/auth/register/", {**base, "username": "nobody", "email": "x@nowhere.test"}, format="json")
    assert bad.status_code == 400 and "invite" in bad.json()["errors"]
    lookup = api_client.get(f"/api/organizations/lookup/?invite={acme.invite_code}")
    assert lookup.json()["data"]["organization"]["name"] == "Acme"
    ok = api_client.post("/api/auth/register/", {**base, "username": "joiner", "email": "j@x.test",
                                                  "invite": acme.invite_code}, format="json")
    assert ok.status_code == 201
    from django.contrib.auth import get_user_model
    assert get_user_model().objects.get(username="joiner").organization == acme


@pytest.mark.django_db
def test_domain_signup_only_for_enabled_company_domains(api_client, acme, settings):
    settings.SIGNUP_REQUIRES_ORGANIZATION = True
    acme.allowed_email_domains = ["acme.test"]
    acme.allow_domain_signup = True
    acme.save()
    base = {"first_name": "A", "last_name": "B", "age": 30, "gender": "MALE", "password": PASSWORD, "confirm_password": PASSWORD}
    res = api_client.post("/api/auth/register/", {**base, "username": "domainer", "email": "d@acme.test"}, format="json")
    assert res.status_code == 201
    # public providers can never be company domains
    admin = acme.members.create(username="boss", email="boss@acme.test", role="ADMIN")
    bad = client_for(admin).patch("/api/organizations/current/", {"allowed_email_domains": ["gmail.com"]}, format="json")
    assert bad.status_code == 400


@pytest.mark.django_db
def test_personal_invitation_grants_role_and_verifies_email(people, api_client):
    res = client_for(people["acme_admin"]).post("/api/organizations/current/invitations/",
                                                {"email": "newboss@acme.test", "role": "ADMIN"}, format="json")
    assert res.status_code == 201
    inv = Invitation.objects.get()
    assert any("invited to join Acme" in m.subject for m in mail.outbox)
    wrong = api_client.post("/api/auth/register/", {
        "first_name": "N", "last_name": "B", "username": "intruder", "email": "other@acme.test", "age": 30,
        "gender": "MALE", "password": PASSWORD, "confirm_password": PASSWORD, "invite": inv.token}, format="json")
    assert wrong.status_code == 400  # an invitation only works for the address it was sent to
    good = api_client.post("/api/auth/register/", {
        "first_name": "N", "last_name": "B", "username": "newboss", "email": "newboss@acme.test", "age": 30,
        "gender": "MALE", "password": PASSWORD, "confirm_password": PASSWORD, "invite": inv.token}, format="json")
    assert good.status_code == 201
    from django.contrib.auth import get_user_model
    u = get_user_model().objects.get(username="newboss")
    assert u.role == "ADMIN" and u.email_verified and u.organization == people["acme_admin"].organization
    inv.refresh_from_db()
    assert inv.accepted_at is not None


@pytest.mark.django_db
def test_seat_limit_blocks_new_members(api_client, acme):
    acme.max_users = 1
    acme.save()
    acme.members.create(username="only", email="only@acme.test")
    res = api_client.post("/api/auth/register/", {
        "first_name": "N", "last_name": "B", "username": "extra", "email": "extra@x.test", "age": 30, "gender": "MALE",
        "password": PASSWORD, "confirm_password": PASSWORD, "invite": acme.invite_code}, format="json")
    assert res.status_code == 400 and "user limit" in str(res.json()["errors"])


# ---------------------------------------------------------------- policy
def _token_client(api_client, username):
    res = api_client.post("/api/auth/login/", {"identifier": username, "password": PASSWORD}, format="json")
    assert res.status_code == 200, res.json()
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['data']['access']}")
    return c


@pytest.mark.django_db
def test_required_2fa_blocks_everything_except_setup(people, api_client, acme):
    acme.require_mfa = True
    acme.save()
    c = _token_client(api_client, "acme_user")
    blocked = c.get("/api/files/")
    assert blocked.status_code == 403 and blocked.json()["error_code"] == "MFA_SETUP_REQUIRED"
    assert c.get("/api/auth/me/").status_code == 200
    assert c.post("/api/auth/mfa/setup/").status_code == 200


@pytest.mark.django_db
def test_suspended_company_cannot_sign_in(people, api_client, acme):
    c = _token_client(api_client, "acme_user")
    acme.status = Organization.Status.SUSPENDED
    acme.save()
    assert c.get("/api/files/").json()["error_code"] == "ORGANIZATION_SUSPENDED"
    res = api_client.post("/api/auth/login/", {"identifier": "acme_user", "password": PASSWORD}, format="json")
    assert res.status_code == 403 and res.json()["error_code"] == "ORGANIZATION_SUSPENDED"


@pytest.mark.django_db
def test_platform_operator_sees_all_companies(people, django_user_model):
    root = django_user_model.objects.create_superuser("root", "root@platform.test", PASSWORD)
    c = client_for(root)
    names = {o["name"] for o in c.get("/api/organizations/platform/").json()["data"]["results"]}
    assert names == {"Acme", "Globex"}
    assert client_for(people["acme_admin"]).get("/api/organizations/platform/").status_code == 403
    org = Organization.objects.get(slug="globex")
    assert c.patch(f"/api/organizations/platform/{org.pk}/", {"status": "SUSPENDED"}, format="json").status_code == 200
    org.refresh_from_db()
    assert org.status == "SUSPENDED"


@pytest.mark.django_db
def test_logo_must_be_a_real_png_or_jpeg(people):
    import base64

    c = client_for(people["acme_admin"])
    svg = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
    assert c.patch("/api/organizations/current/", {"logo": svg}, format="json").status_code == 400
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 40).decode()
    res = c.patch("/api/organizations/current/", {"logo": png, "primary_color": "#112233"}, format="json")
    assert res.status_code == 200 and res.json()["data"]["primary_color"] == "#112233"
