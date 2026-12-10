import pytest
from sqlalchemy import select

from app.database.models import User, Membership


@pytest.mark.parametrize("role", ["PLANNER", "RESEARCHER"])
def test_removed_roles_are_rejected_by_user_api(client, role):
    response = client.post(
        "/api/v1/users",
        json={
            "username": "legacy-user",
            "full_name": "Legacy User",
            "password": "Legacy-password-123456",
            "role": role,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("role", ["admin", "driver"])
def test_self_registration_never_grants_membership_or_activation(client, database, role):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Pending User",
            "email": "pending@example.org",
            "password": "Pending-password-123456",
            "requested_role": role,
        },
    )
    assert response.status_code == 202, response.text
    with database.transaction() as db:
        user = db.scalar(select(User).where(User.email == "pending@example.org"))
        assert user.role.value == role.upper()
        assert not user.is_active and not user.email_verified
        assert not db.scalar(select(Membership.id).where(Membership.user_id == user.id))


@pytest.mark.parametrize("role", ["planner", "researcher"])
def test_registration_rejects_removed_roles(client, role):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Legacy User",
            "email": "legacy@example.org",
            "password": "Legacy-password-123456",
            "requested_role": role,
        },
    )
    assert response.status_code == 422


def test_contracts_have_only_two_roles_and_no_independent_publish_grant(client, account):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    assert schemas["Role"]["enum"] == ["ADMIN", "DRIVER"]
    assert schemas["FrontUser"]["properties"]["role"]["enum"] == ["admin", "driver"]
    for schema in ["UserOut", "FrontUser", "UserPatch", "UserInvitation"]:
        assert "publishPermission" not in schemas[schema]["properties"]
        assert "publish_permission" not in schemas[schema]["properties"]
    response = client.patch("/api/v1/users/" + account["user_id"], json={"publishPermission": False})
    assert response.status_code == 422
