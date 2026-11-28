'use client';
import { useState } from 'react';
import { Check, Clock3, MapPin, Navigation, Package, ShieldCheck, Truck } from 'lucide-react';
import { useApp } from './provider';
import { useAuth } from './auth-provider';
import { RouteEventControls } from './route-event-controls';
import { Button, Empty, Modal, PageHeading, Progress, Tag } from './ui';
import { number, km } from '@/lib/format';
export function DriverPage() {
  const { data, date, deliver, toast } = useApp();
  const { user } = useAuth();
  const [vehicleId, setVehicleId] = useState(
      user?.role === 'driver' ? (user.vehicleId ?? '') : (data.vehicles[0]?.id ?? ''),
    ),
    [confirm, setConfirm] = useState(false),
    [busy, setBusy] = useState(false);
  const v = data.vehicles.find((v) => v.id === vehicleId),
    route = data.plan.routes.find((r) => r.vehicleId === vehicleId);
  const stops = (route?.stops ?? []).flatMap((s) => {
    const o = data.orders.find((o) => o.id === s.orderId && o.date === date);
    return o ? [{ ...s, order: o }] : [];
  });
  const next = stops.find((s) => s.order.status !== 'delivered' && s.order.status !== 'cancelled');
  const done = stops.filter((s) => s.order.status === 'delivered').length;
  return (
    <div className="page-enter">
      <PageHeading
        title="Sürücü ekranı"
        description="Sıradaki teslimatınız, rota sıranız ve gün içindeki ilerlemeniz."
      >
        {user?.role !== 'driver' ? (
          <label className="driver-picker">
            <Truck size={16} />
            <select
              aria-label="Sürücü aracı seç"
              value={vehicleId}
              onChange={(e) => setVehicleId(e.target.value)}
            >
              {data.vehicles.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.plate} · {v.driver}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <Tag tone="green">{v?.plate ?? 'Araç ataması bekleniyor'}</Tag>
        )}
      </PageHeading>
      <div className="driver-demo-notice">
        <ShieldCheck size={16} />
        {user?.role === 'driver'
          ? 'Yalnız size atanmış aracın rotasını ve teslimatlarını görüyorsunuz.'
          : 'Yönetici önizlemesi. Sürücü hesaplarında araç seçimi bulunmaz; yalnız atanmış rota gösterilir.'}
      </div>
      <div className="driver-layout">
        <div>
          <section className="driver-hero card">
            <div className="driver-greeting">
              <span className="driver-avatar-large">{v?.driver[0]}</span>
              <div>
                <p>Kolay gelsin,</p>
                <h2>{v?.driver.split(' ')[0]} 👋</h2>
              </div>
              <Tag tone="green">Plan v{data.plan.version}</Tag>
            </div>
            <div className="driver-daily-progress">
              <span>
                Bugünkü teslimatlar
                <strong>
                  {done} / {stops.length}
                </strong>
              </span>
              <Progress value={stops.length ? (done / stops.length) * 100 : 0} />
              <p>{stops.length - done} teslimatınız kaldı. Güvenli yolculuklar.</p>
            </div>
            {stops.length > 0 && <RouteEventControls vehicleId={vehicleId} driverMode />}
          </section>
          {next ? (
            <section className="card next-delivery">
              <div className="next-label">
                <span className="live-dot" />
                SIRADAKİ TESLİMAT
                <Tag tone="blue">
                  Durak {stops.findIndex((s) => s.order.id === next.order.id) + 1}
                </Tag>
              </div>
              <h2>{next.order.customer}</h2>
              <p className="next-address">
                <MapPin size={19} />
                {next.order.address}, {next.order.district}
              </p>
              <div className="next-meta">
                <span>
                  <Clock3 size={17} />
                  <small>Teslimat aralığı</small>
                  <strong>
                    {next.order.windowStart} – {next.order.windowEnd}
                  </strong>
                </span>
                <span>
                  <Package size={17} />
                  <small>Paket bilgisi</small>
                  <strong>
                    {number(next.order.weightKg)} kg · {number(next.order.volumeM3, 2)} m³
                  </strong>
                </span>
              </div>
              <div className="next-id">
                <span>{next.order.externalId}</span>
                <span>{next.order.serviceMinutes} dk hizmet süresi</span>
              </div>
              <div className="next-actions">
                <a
                  href={`https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${data.settings.depotLat}%2C${data.settings.depotLng}%3B${next.order.lat}%2C${next.order.lng}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="button button-secondary"
                >
                  <Navigation size={17} />
                  Yol tarifi
                </a>
                <Button icon={Check} onClick={() => setConfirm(true)}>
                  Teslim edildi
                </Button>
              </div>
              <p className="form-hint">
                Yol tarifi depo çıkışını temel alır; canlı konum kullanılmaz.
              </p>
            </section>
          ) : (
            <section className="card">
              <Empty
                icon={Check}
                title={stops.length ? 'Bugünün teslimatları tamamlandı' : 'Henüz bir rota atanmadı'}
                description={
                  stops.length
                    ? 'Tüm teslimatlar kaydedildi. Elinize sağlık.'
                    : 'Yayımlanan planınız olduğunda teslimatlar burada görünür.'
                }
              />
            </section>
          )}
        </div>
        <section className="card driver-timeline">
          <div className="card-heading">
            <div>
              <h2>Günlük rotanız</h2>
              <p>
                {v?.plate} · {route ? km(route.distanceKm) : '0 km'}
              </p>
            </div>
            <Tag>{stops.length} durak</Tag>
          </div>
          <ol>
            {stops.map((s, i) => (
              <li
                key={s.order.id}
                className={
                  s.order.status === 'delivered'
                    ? 'completed'
                    : next?.order.id === s.order.id
                      ? 'next'
                      : ''
                }
              >
                <span className="driver-stop-number">
                  {s.order.status === 'delivered' ? <Check size={15} /> : i + 1}
                </span>
                <div>
                  <strong>{s.order.customer}</strong>
                  <p>{s.order.district}</p>
                  <small>
                    {s.order.status === 'delivered'
                      ? 'Teslim edildi'
                      : `${s.order.windowStart}–${s.order.windowEnd}`}
                  </small>
                </div>
                {next?.order.id === s.order.id && <Tag tone="green">Sıradaki</Tag>}
              </li>
            ))}
          </ol>
          {!stops.length && <p className="empty-small">Bu araç için teslimat yok.</p>}
        </section>
      </div>
      {confirm && next && (
        <Modal
          title="Teslimatı tamamla"
          description={`${next.order.externalId} · ${next.order.customer}`}
          onClose={() => setConfirm(false)}
        >
          <div className="modal-body">
            <p>
              Paketin alıcıya teslim edildiğini onaylıyor musunuz? Bu işlem teslimat kaydını ve
              planın veri sürümünü günceller.
            </p>
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              Vazgeç
            </Button>
            <Button
              icon={Check}
              loading={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await deliver(next.order.id);
                  setConfirm(false);
                } catch (e) {
                  toast((e as Error).message, 'error');
                } finally {
                  setBusy(false);
                }
              }}
            >
              Teslimatı onayla
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
