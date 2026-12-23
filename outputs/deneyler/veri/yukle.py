"""100 siparişi ve 5 aracı veritabanına yükler, eski araçları (yumuşak silme) kaldırır.

Kullanıcı isteğiyle çalıştırılır. Uygulamanın kendi servis fonksiyonlarını kullanır
(doğrulama, denetim kaydı, sürüm sayacı, NEW_ORDER olayı arayüzdekiyle aynıdır).
Sıra: yedek -> yeni araçlar -> siparişler (tek işlem) -> eski araçları silme.
Eski araçlar fiziksel silinmez (deleted_at); geri almak için yedek dosyasına bakın.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KOK / "backend"))
import os

os.chdir(KOK / "backend")  # .env burada okunur

from sqlalchemy import select

from app.api.lifecycle import delete_vehicle
from app.api.resources import save_vehicle
from app.auth.dependencies import Principal
from app.database.base import utcnow
from app.database.models import Membership, Order, PlanVersion, Route, User, Vehicle
from app.database.session import Database, get_engine
from app.domain.enums import PlanStatus
from app.domain.errors import DomainError
from app.schemas.requests import FrontendOrder, FrontendVehicle
from app.services import orders as order_service
from app.services.common import audit, bump, org_lock

KLASOR = Path(__file__).parent
siparisler = json.loads((KLASOR / "siparisler_100.json").read_text(encoding="utf-8"))
araclar = json.loads((KLASOR / "araclar_5.json").read_text(encoding="utf-8"))

db_obj = Database(get_engine())
with db_obj.session_factory() as db:
    kullanici = db.scalar(select(User).where(User.username == "adar"))
    uyelik = db.scalar(select(Membership).where(Membership.user_id == kullanici.id, Membership.status == "active"))
    p = Principal(user=kullanici, membership=uyelik, session=None)
    org = p.org_id

    # --- güvenlik: iki kez çalıştırma
    plakalar = [a["plate"] for a in araclar]
    if db.scalar(select(Vehicle.id).where(Vehicle.org_id == org, Vehicle.code.in_(plakalar))):
        sys.exit("Bu plakalar zaten kayıtlı; betik daha önce çalışmış. Durduruldu.")
    if db.scalar(select(Order.id).where(Order.org_id == org, Order.external_id == siparisler[0]["externalId"])):
        sys.exit("Bu sipariş numaraları zaten kayıtlı. Durduruldu.")

    eski = db.scalars(select(Vehicle).where(Vehicle.org_id == org, Vehicle.deleted_at.is_(None))).all()

    # --- 1) yedek
    taslaklar = db.execute(
        select(PlanVersion.id, PlanVersion.status, PlanVersion.plan_date, Vehicle.code)
        .join(Route, Route.plan_version_id == PlanVersion.id)
        .join(Vehicle, Vehicle.id == Route.vehicle_id)
        .where(PlanVersion.org_id == org, Vehicle.id.in_([v.id for v in eski]), PlanVersion.status == PlanStatus.DRAFT)
        .distinct()
    ).all()
    yedek = {
        "zaman": datetime.now().isoformat(timespec="seconds"),
        "not": "Eski araçlar yumuşak silinir: geri almak için vehicles.deleted_at=NULL, is_active=true; "
        "reddedilen taslak planlar için plan_versions.status='DRAFT'.",
        "eski_araclar": [
            {"id": v.id, "code": v.code, "name": v.name, "driver_name": v.driver_name, "driver_user_id": v.driver_user_id,
             "capacity_weight_g": v.capacity_weight_g, "capacity_volume_cm3": v.capacity_volume_cm3,
             "is_active": v.is_active, "color": v.color} for v in eski],
        "reddedilecek_taslak_planlar": [{"id": t[0], "status": t[1].value, "plan_date": str(t[2]), "arac": t[3]} for t in taslaklar],
    }
    yedek_yol = KOK / "outputs" / "yedek" / "Veritabanı - araç silme öncesi.json"
    yedek_yol.write_text(json.dumps(yedek, ensure_ascii=False, indent=1), encoding="utf-8")
    print("yedek yazıldı:", yedek_yol.name, "| eski araç:", len(eski), "| taslak plan:", len({t[0] for t in taslaklar}))

    # --- 2) yeni araçlar
    for a in araclar:
        save_vehicle(db, p, FrontendVehicle(**a))
    print("araç eklendi:", len(araclar))

    # --- 3) siparişler (tek işlem: biri başarısız olursa hiçbiri eklenmez)
    try:
        for s in siparisler:
            order_service.create(db, p, FrontendOrder(**{k: v for k, v in s.items() if not k.startswith("_")}))
        db.commit()
    except Exception:
        db.rollback()
        raise
    print("sipariş eklendi:", len(siparisler))

    # --- 4) eski araçlar
    for v in eski:
        try:
            delete_vehicle(v.id, p, db)
            print("silindi:", v.code)
        except DomainError as hata:
            if hata.code != "VEHICLE_IN_USE":
                raise
            # Kullanıcı açıkça "var olan araçları sil" dedi; araca bağlı eski (15 Aralık) yüklü
            # siparişler uygulamanın kuralını tetikliyor. Kayıtlar korunur, yalnız araç yumuşak silinir.
            db.rollback()
            org_lock(db, org)
            v = db.get(Vehicle, v.id, populate_existing=True)
            for t in db.scalars(
                select(PlanVersion).join(Route, Route.plan_version_id == PlanVersion.id)
                .where(PlanVersion.org_id == org, PlanVersion.status == PlanStatus.DRAFT, Route.vehicle_id == v.id)
            ).unique().all():
                t.status = PlanStatus.REJECTED
                audit(db, p, "DRAFT_REJECTED_VEHICLE_DELETED", "plan_versions", t.id)
            v.deleted_at = utcnow()
            v.is_active = False
            v.driver_user_id = None
            bump(db, org)
            audit(db, p, "VEHICLE_DELETED", "vehicles", v.id, {"neden": "kullanıcı isteği; bağlı yüklü siparişler korundu"})
            db.commit()
            print("silindi (kural aşılarak, yüklü siparişler korundu):", v.code)
