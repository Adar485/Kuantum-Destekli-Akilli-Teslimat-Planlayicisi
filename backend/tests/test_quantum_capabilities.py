from importlib import import_module
from pydantic import SecretStr


def test_capabilities_do_not_probe_ibm_or_expose_credentials(client, database, monkeypatch):
    module = import_module("app.api.quantum_capabilities")
    settings = client.app.state.settings
    settings.enable_qpu = True
    settings.ibm_quantum_token = SecretStr("capability-secret-not-for-output")
    settings.ibm_quantum_backend = "test-only-backend"

    def installed(name):
        assert database.engine.pool.checkedout() == 0
        return object()

    monkeypatch.setattr(module, "find_spec", installed)
    response = client.get("/api/quantum/capabilities")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["qpu_configured"] and body["simulator_available"]
    assert body["qpu_state"] == "CONFIGURED_NOT_VERIFIED"
    assert body["real_hardware_verified"] is False
    assert "capability-secret" not in response.text
    assert "test-only-backend" not in response.text
    settings.enable_qpu = False
    assert client.get("/api/quantum/capabilities").json()["qpu_configured"] is False
    client.post("/api/auth/logout", json={})
    assert client.get("/api/quantum/capabilities").status_code == 401


def test_driver_cannot_read_quantum_configuration(client, database, account):
    from sqlalchemy import select
    from app.database.models import User, Membership
    from app.domain.enums import Role

    with database.transaction() as db:
        db.get(User, account["user_id"]).role = Role.DRIVER
        membership = db.scalar(select(Membership).where(Membership.user_id == account["user_id"]))
        membership.role = Role.DRIVER
    assert client.get("/api/quantum/capabilities").status_code == 403
