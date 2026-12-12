'use client';
import { useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Check,
  Clock3,
  Download,
  ListOrdered,
  LockKeyhole,
  MapPin,
  Package,
  Play,
  Send,
  ShieldCheck,
  Truck,
} from 'lucide-react';
import { useApp } from './provider';
import { useAuth } from './auth-provider';
import { RouteEventControls } from './route-event-controls';
import { can } from '@/lib/access';
import { Button, Empty, ErrorNote, IconButton, Modal, PageHeading, Progress, Tag } from './ui';
import { DeliveryMap } from './delivery-map';
import { OrderDetails } from './order-forms';
import { PlanningModal } from './planning-form';
import { downloadFile, duration, km, number, timeLabel } from '@/lib/format';
import { routeLoad } from '@/lib/domain';
import { vehicleRouteColor, vehicleRouteColorIndices } from '@/lib/order-route-colors';
export function RoutesPage() {
  const { user } = useAuth();
  const mayPlan = can(user, 'plans:run'),
    mayPublish = can(user, 'plans:publish');
  const { data, date, publish, reorder, toast } = useApp();
  const params = useSearchParams();
  const [vehicle, setVehicle] = useState(params.get('vehicle') ?? ''),
    [showDraft, setShowDraft] = useState(!!data.draft),
    [planning, setPlanning] = useState(false),
    [orderId, setOrderId] = useState<string | null>(null),
    [confirm, setConfirm] = useState(false),
    [busy, setBusy] = useState(false);
  const plan = showDraft && data.draft ? data.draft : data.plan;
  const routes = plan.routes.filter((r) =>
    r.stops.some((s) => data.orders.some((o) => o.id === s.orderId && o.date === date)),
  );
  const plannedOrderIds = new Set(routes.flatMap((r) => r.stops.map((s) => s.orderId)));
  const focusedRoute = routes.find((r) => r.vehicleId === vehicle);
  const route = focusedRoute ?? routes[0];
  const v = data.vehicles.find((v) => v.id === route?.vehicleId);
  const vehicleIndices = vehicleRouteColorIndices(plan.routes);
  const routeColor = v && (vehicleRouteColor(vehicleIndices, v.id) ?? v.color);
  const focusedColor = focusedRoute && routeColor;
  const load = routeLoad(route, data.orders);
  const estimateOverdue =
    route?.remainingDurationMinutes === 0 &&
    route.stops.some((s) =>
      data.orders.some(
        (o) => o.id === s.orderId && o.status !== 'delivered' && o.status !== 'cancelled',
      ),
    );
  const selected = data.orders.find((o) => o.id === orderId);
  const stale = !!data.draft && data.draft.baseVersion !== data.revision;
  return (
    <div className="page-enter">
      <PageHeading
        title="Rota planlama"
        description="Her durağı görün, kapasiteyi kontrol edin ve planınızı sahaya taşıyın."
      >
        <Button
          variant="secondary"
          icon={Download}
          onClick={() =>
            downloadFile(`teslimat-plani-v${plan.version}.json`, JSON.stringify(plan, null, 2))
          }
        >
          Planı indir
        </Button>
        <Button hidden={!mayPlan} icon={Play} onClick={() => setPlanning(true)}>
          Plan oluştur
        </Button>
      </PageHeading>
      <div className="plan-toolbar">
        <div className="segmented">
          <button
            className={!showDraft || !data.draft ? 'active' : ''}
            onClick={() => setShowDraft(false)}
          >
            Yayımlanan plan <span>v{data.plan.version}</span>
          </button>
          <button
            disabled={!data.draft}
            className={showDraft && data.draft ? 'active' : ''}
            onClick={() => setShowDraft(true)}
          >
            Taslak {data.draft && <span>v{data.draft.version}</span>}
          </button>
        </div>
        <div className="plan-toolbar-right">
          <span className="plan-verification">
            <ShieldCheck size={15} />
            {showDraft && data.draft ? 'Taslak kontrolü' : 'Yayımlanmış plan'}
          </span>
          {mayPublish && showDraft && data.draft && (
            <Button
              icon={Send}
              disabled={stale || !data.draft.validated}
              onClick={() => setConfirm(true)}
            >
              Planı yayımla
            </Button>
          )}
        </div>
      </div>
      {stale && showDraft && (
        <ErrorNote>
          Bu taslak hazırlanırken veriler değişti. Yeni plan oluşturun; eski taslak yayımlanamaz.
        </ErrorNote>
      )}
      {routes.length ? (
        <div className="route-layout">
          <section className="card route-sidebar">
            <div className="route-selector">
              <label htmlFor="route-vehicle">Araç rotası</label>
              <select
                id="route-vehicle"
                value={route?.vehicleId ?? ''}
                style={{ color: focusedColor }}
                onChange={(e) => setVehicle(e.target.value)}
              >
                {routes.map((r) => {
                  const v = data.vehicles.find((v) => v.id === r.vehicleId);
                  return (
                    <option key={r.vehicleId} value={r.vehicleId}>
                      {v?.plate} · {v?.driver}
                    </option>
                  );
                })}
              </select>
            </div>
            {v && route && (
              <>
                <div className="route-driver">
                  <span
                    className="vehicle-icon"
                    style={{ color: routeColor, background: `color-mix(in srgb, ${routeColor} 8%, transparent)` }}
                  >
                    <Truck size={23} />
                  </span>
                  <div>
                    <strong>{v.plate}</strong>
                    <p>{v.driver}</p>
                  </div>
                  <Tag tone="green">{route.stops.length} durak</Tag>
                </div>
                <div className="route-mini-stats">
                  <span>
                    <MapPin size={15} />
                    <strong>{km(route.distanceKm)}</strong>
                    <small>Tahmini mesafe</small>
                  </span>
                  <span>
                    <Clock3 size={15} />
                    <strong>
                      {estimateOverdue
                        ? 'Tahmin güncel değil'
                        : duration(route.remainingDurationMinutes ?? route.durationMinutes)}
                    </strong>
                    <small>
                      {estimateOverdue
                        ? 'Planlanan dönüş geçti'
                        : route.remainingFrom
                          ? `Kalan süre · ${timeLabel(route.remainingFrom)} itibarıyla`
                          : 'Tahmini süre'}
                    </small>
                  </span>
                </div>
                <RouteEventControls vehicleId={v.id} />
                <div className="route-capacity">
                  <div>
                    <span>Ağırlık kapasitesi</span>
                    <strong>
                      {number(load.kg)} / {number(v.capacityKg)} kg
                    </strong>
                  </div>
                  <Progress value={(load.kg / v.capacityKg) * 100} color={routeColor} />
                </div>
                <div className="stop-list-heading">
                  <ListOrdered size={16} />
                  <strong>Durak sırası</strong>
                  <span>{showDraft && data.draft ? 'Taslak' : 'Yayımlandı'}</span>
                </div>
                <ol className="stop-list">
                  <li className="stop depot-stop">
                    <span className="stop-number depot-number">
                      <Package size={14} />
                    </span>
                    <div>
                      <strong>{data.settings.depotName}</strong>
                      <small>
                        {route.startAt
                          ? `Planlanan başlangıç · ${timeLabel(route.startAt)}`
                          : `Vardiya başlangıcı · ${v.shiftStart}`}
                      </small>
                    </div>
                  </li>
                  {route.stops.map((s, i) => {
                    const o = data.orders.find((o) => o.id === s.orderId);
                    if (!o) return null;
                    return (
                      <li
                        className={`stop ${o.status === 'delivered' ? 'stop-done' : ''}`}
                        key={s.orderId}
                      >
                        <span
                          className="stop-number"
                          style={{ borderColor: routeColor, color: routeColor }}
                        >
                          {o.status === 'delivered' ? <Check size={13} /> : i + 1}
                        </span>
                        <button className="stop-info" onClick={() => setOrderId(o.id)}>
                          <strong>
                            {o.customer}
                            {s.locked && <LockKeyhole size={12} />}
                          </strong>
                          <small>
                            {o.district} · {number(o.weightKg)} kg
                          </small>
                          <span>
                            {s.eta}{' '}
                            <span className="muted">
                              / {o.windowStart}–{o.windowEnd}
                            </span>
                          </span>
                        </button>
                        {mayPlan &&
                          showDraft &&
                          data.draft &&
                          o.status !== 'delivered' &&
                          !s.locked && (
                            <div className="stop-reorder">
                              <IconButton
                                icon={ArrowUp}
                                label={`${o.customer} durağını yukarı taşı`}
                                disabled={i === 0}
                                onClick={async () => {
                                  try {
                                    await reorder(route.vehicleId, i, -1);
                                  } catch (e) {
                                    toast((e as Error).message, 'error');
                                  }
                                }}
                              />
                              <IconButton
                                icon={ArrowDown}
                                label={`${o.customer} durağını aşağı taşı`}
                                disabled={i === route.stops.length - 1}
                                onClick={async () => {
                                  try {
                                    await reorder(route.vehicleId, i, 1);
                                  } catch (e) {
                                    toast((e as Error).message, 'error');
                                  }
                                }}
                              />
                            </div>
                          )}
                      </li>
                    );
                  })}
                  <li className="stop depot-stop">
                    <span className="stop-number depot-number">
                      <Package size={14} />
                    </span>
                    <div>
                      <strong>Depoya dönüş</strong>
                      <small>
                        {route.endAt
                          ? `Tahmini dönüş · ${timeLabel(route.endAt)}`
                          : `Vardiya sonu · ${v.shiftEnd}`}
                      </small>
                    </div>
                  </li>
                </ol>
                <p className="route-note">
                  <LockKeyhole size={13} />
                  Kilitli ve teslim edilmiş duraklar taşınamaz.
                </p>
              </>
            )}
          </section>
          <section className="card route-map-card">
            <div className="route-map-heading">
              <span>
                <MapPin size={16} color={focusedColor} />
                <strong>{focusedRoute ? (v?.plate ?? focusedRoute.vehicleId) : 'Tüm araç rotaları'}</strong>
              </span>
              <button
                className="text-link"
                onClick={() => setVehicle(focusedRoute ? '' : (route?.vehicleId ?? ''))}
              >
                {focusedRoute ? 'Tüm rotaları göster' : 'Seçili araca odaklan'}
              </button>
            </div>
            <DeliveryMap
              orders={data.orders.filter((o) => o.date === date && plannedOrderIds.has(o.id))}
              vehicles={data.vehicles}
              plan={plan}
              routes={routes}
              settings={data.settings}
              selectedVehicle={focusedRoute?.vehicleId}
              onOrder={setOrderId}
              large
            />
            <div className="route-map-bottom">
              <div>
                <ShieldCheck size={17} />
                <span>
                  Plan v{plan.version}
                  <small>
                    {routes.length} araç · {routes.reduce((n, r) => n + r.stops.length, 0)} teslimat
                    noktası
                  </small>
                </span>
              </div>
              <Link href="/surucu" className="text-link">
                Sürücü görünümü <ArrowRight size={15} />
              </Link>
            </div>
          </section>
        </div>
      ) : (
        <section className="card">
          <Empty
            title="Bu gün için rota bulunmuyor"
            description="Siparişlerinizi ekleyin ve ilk planı oluşturun."
            icon={MapPin}
          >
            <Button hidden={!mayPlan} icon={Play} onClick={() => setPlanning(true)}>
              Plan oluştur
            </Button>
          </Empty>
        </section>
      )}
      {planning && <PlanningModal onClose={() => setPlanning(false)} />}{' '}
      {selected && <OrderDetails order={selected} onClose={() => setOrderId(null)} />}{' '}
      {confirm && (
        <Modal
          title="Planı sahaya yayımla"
          description={`Plan v${data.draft?.version} sürücü ekranındaki aktif plan olacak.`}
          onClose={() => setConfirm(false)}
        >
          <div className="modal-body">
            <p>
              Yayımlamadan önce durak sırasını, kapasiteleri ve teslimat pencerelerini
              incelediğinizden emin olun. Yayımlama sırasında sunucu planı yeniden doğrular.
            </p>
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              İncelemeye dön
            </Button>
            <Button
              icon={Send}
              loading={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await publish();
                  setShowDraft(false);
                  setConfirm(false);
                } catch (e) {
                  toast((e as Error).message, 'error');
                } finally {
                  setBusy(false);
                }
              }}
            >
              Planı yayımla
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
