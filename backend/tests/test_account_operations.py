from sqlalchemy import select
from app.database.models import User,Membership,MailOutbox,Order,Vehicle
from app.mailer import send_one

def test_operator_cli_creates_only_actual_admin(database,settings,monkeypatch):
    from app import cli
    answers=iter(["New business","New administrator","operator@example.org","operator-admin"])
    monkeypatch.setattr(cli,"get_settings",lambda:settings)
    monkeypatch.setattr("builtins.input",lambda prompt:next(answers))
    monkeypatch.setattr(cli,"getpass",lambda prompt:"Operator-password-123456")
    monkeypatch.setattr("sys.argv",["cli","init-admin"])
    cli.main()
    with database.transaction() as db:
        user=db.scalar(select(User).where(User.email=="operator@example.org"))
        assert user and user.is_active and user.email_verified and user.password_hash!="Operator-password-123456"
        assert db.scalar(select(Membership).where(Membership.user_id==user.id)).role.value=="ADMIN"
        assert not db.scalars(select(Order)).all() and not db.scalars(select(Vehicle)).all()

def test_disabled_canonical_user_can_be_activated(client):
    response=client.post("/api/users",json={"username":"inactive-user","full_name":"Inactive User","email":"inactive@example.org",
        "password":"Inactive-password-123456","role":"DRIVER","is_active":False})
    assert response.status_code==201,response.text
    identity=response.json()["id"]
    response=client.patch("/api/users/"+identity,json={"is_active":True})
    assert response.status_code==200 and response.json()["is_active"],response.text
    login=client.post("/api/auth/login",json={"email":"inactive@example.org","password":"Inactive-password-123456"})
    assert login.status_code==200,login.text
    client.headers["X-CSRF-Token"]=login.json()["csrfToken"]
    assert client.get("/api/users").status_code==403
    for path in ["/api/orders", "/api/vehicles", "/api/runs", "/api/experiments", "/api/datasets"]:
        assert client.get(path).status_code == 403, path
    assert client.post("/api/datasets",json={"name":"Disallowed","snapshot":{}}).status_code==403

def test_mail_outbox_uses_reconstructed_link_without_real_smtp(client,database,settings,monkeypatch):
    messages=[]
    class FakeSMTP:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def starttls(self,**kwargs):pass
        def send_message(self,message):messages.append(message)
    monkeypatch.setattr("app.mailer.smtplib.SMTP",FakeSMTP)
    response=client.post("/api/auth/forgot-password",json={"email":"admin@example.org"})
    assert response.status_code==202
    configured=settings.model_copy(update={"smtp_host":"test.invalid","smtp_from":"noreply@example.org"})
    assert send_one(database,configured)
    assert len(messages)==1 and "/sifre-sifirla?token=" in messages[0].get_content()
    with database.transaction() as db:
        mail=db.scalar(select(MailOutbox))
        assert mail.status=="sent" and mail.attempts==1
    assert not send_one(database,configured)
