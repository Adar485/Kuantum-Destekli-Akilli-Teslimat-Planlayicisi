import pytest
from sqlalchemy import select
from app.database.models import User, Membership, RegistrationRequest, ActionToken, Organization
from app.auth.security import token_value
from app.domain.enums import Role

PASSWORD = "Registration-password-123456"


def signup(
    client, database, settings, role="driver", email="applicant@example.org", verify=True, org_id=None
):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Applicant User",
            "email": email,
            "password": PASSWORD,
            "requested_role": role,
            **({"org_id": org_id} if org_id else {}),
        },
    )
    assert response.status_code == 202, response.text
    with database.transaction() as db:
        user = db.scalar(select(User).where(User.email == email))
        request = db.scalar(select(RegistrationRequest).where(RegistrationRequest.user_id == user.id))
        result = {"user_id": user.id, "request_id": request.id, "password_hash": user.password_hash}
        token = db.scalar(
            select(ActionToken).where(ActionToken.user_id == user.id, ActionToken.purpose == "verify")
        )
        raw = token_value(token, settings)
    if verify:
        response = client.post("/api/v1/auth/verify-email", json={"token": raw})
        assert response.status_code == 200, response.text
    return result


@pytest.mark.parametrize("role", ["admin", "driver"])
def test_verified_signup_can_be_approved_and_login_with_original_password(
    client, database, settings, account, role
):
    ids = signup(client, database, settings, role)
    listed = client.get("/api/v1/registration-requests").json()
    assert listed["total"] == 1 and listed["items"][0]["status"] == "pending"
    assert listed["items"][0]["requested_role"] == role.upper()
    response = client.post("/api/v1/registration-requests/" + ids["request_id"] + "/approve", json={})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    with database.transaction() as db:
        user = db.get(User, ids["user_id"])
        member = db.scalar(select(Membership).where(Membership.user_id == user.id))
        row = db.get(RegistrationRequest, ids["request_id"])
        assert user.password_hash == ids["password_hash"] and user.is_active and user.email_verified
        assert member.status == "active" and member.role.value == role.upper()
        assert row.reviewed_by == account["user_id"] and row.resolved_role == role.upper()
    assert client.get("/api/v1/registration-requests").json()["total"] == 0
    assert client.get("/api/v1/registration-requests?status=approved").json()["total"] == 1
    assert (
        client.post("/api/v1/registration-requests/" + ids["request_id"] + "/approve", json={}).status_code
        == 409
    )
    login = client.post("/api/v1/auth/login", json={"email": "applicant@example.org", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["user"]["role"] == role, login.text


def test_unverified_requests_are_hidden_and_cannot_be_decided(client, database, settings):
    ids = signup(client, database, settings, verify=False)
    assert client.get("/api/v1/registration-requests").json()["total"] == 0
    for action in ["approve", "reject"]:
        response = client.post(f"/api/v1/registration-requests/{ids['request_id']}/{action}", json={})
        assert response.status_code == 409, response.text


def test_rejection_keeps_login_disabled_and_invalidates_pending_invitation(client, database, settings):
    ids = signup(client, database, settings)
    invite = client.post(
        "/api/v1/users/invitations",
        json={"name": "Applicant User", "email": "applicant@example.org", "role": "driver"},
    )
    assert invite.status_code == 201, invite.text
    with database.transaction() as db:
        token = db.scalar(
            select(ActionToken).where(ActionToken.user_id == ids["user_id"], ActionToken.purpose == "invite")
        )
        old_invitation = token_value(token, settings)
    response = client.post(
        f"/api/v1/registration-requests/{ids['request_id']}/reject",
        json={"reason": "İşletme başvurusu uygun değil."},
    )
    assert response.status_code == 200 and response.json()["status"] == "rejected", response.text
    assert client.get("/api/v1/registration-requests?status=rejected").json()["total"] == 1
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "applicant@example.org", "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/reset-password", json={"token": old_invitation, "new_password": PASSWORD}
        ).status_code
        == 400
    )
    assert (
        client.post(f"/api/v1/registration-requests/{ids['request_id']}/approve", json={}).status_code == 409
    )


def test_admin_controls_final_role_and_driver_cannot_review(client, database, settings):
    ids = signup(client, database, settings, role="admin")
    response = client.post(
        f"/api/v1/registration-requests/{ids['request_id']}/approve", json={"role": "DRIVER"}
    )
    assert response.status_code == 200 and response.json()["resolved_role"] == "DRIVER"
    login = client.post("/api/v1/auth/login", json={"email": "applicant@example.org", "password": PASSWORD})
    assert login.status_code == 200
    client.headers["X-CSRF-Token"] = login.json()["csrfToken"]
    assert client.get("/api/v1/registration-requests").status_code == 403
    for action in ["approve", "reject"]:
        assert (
            client.post(f"/api/v1/registration-requests/{ids['request_id']}/{action}", json={}).status_code
            == 403
        )


def test_requests_are_scoped_to_target_organization(client, database, settings, account):
    with database.transaction() as db:
        org = Organization(name="Other business")
        manager = User(
            username="other-manager",
            full_name="Other Manager",
            role=Role.ADMIN,
            is_active=True,
            email_verified=True,
            password_hash="test-only-hash",
        )
        db.add_all([org, manager])
        db.flush()
        db.add(Membership(org_id=org.id, user_id=manager.id, role=Role.ADMIN, status="active"))
        other_org = org.id
    options = client.get("/api/v1/auth/registration-organizations").json()
    assert {o["id"] for o in options} == {account["org_id"], other_org}
    missing = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Applicant",
            "email": "missing@example.org",
            "password": PASSWORD,
            "requested_role": "driver",
        },
    )
    assert missing.status_code == 422
    ids = signup(client, database, settings, org_id=other_org)
    assert client.get("/api/v1/registration-requests").json()["total"] == 0
    for action in ["approve", "reject"]:
        assert (
            client.post(f"/api/v1/registration-requests/{ids['request_id']}/{action}", json={}).status_code
            == 404
        )


def test_duplicate_registration_does_not_replace_password_or_create_duplicate_request(
    client, database, settings
):
    ids = signup(client, database, settings)
    payload = {
        "name": "Replacement Name",
        "email": "applicant@example.org",
        "password": "Wrong-password-123456",
        "requested_role": "admin",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 202
    payload["password"] = PASSWORD
    assert client.post("/api/v1/auth/register", json=payload).status_code == 202
    with database.transaction() as db:
        user = db.get(User, ids["user_id"])
        assert user.password_hash == ids["password_hash"] and user.full_name == "Applicant User"
        assert len(db.scalars(select(RegistrationRequest)).all()) == 1
