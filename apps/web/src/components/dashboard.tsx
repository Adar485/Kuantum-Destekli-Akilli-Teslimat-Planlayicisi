'use client';
import { useState } from 'react';
import Link from 'next/link';
import {
  ArrowRight,
  Check,
  ChevronRight,
  CircleCheck,
  Clock3,
  Download,
  MapPin,
  Package,
  Plus,
  Route as RouteIcon,
  Truck,
  Workflow,
} from 'lucide-react';
import { useApp } from './provider';
import { Button, CardHeading, PageHeading, Progress, Stat, Tag } from './ui';
import { DeliveryMap } from './delivery-map';
import { OrderDetails, OrderForm } from './order-forms';
import { km, number, timeLabel, downloadFile } from '@/lib/format';
import { routeLoad } from '@/lib/domain';
export function Dashboard() {
  const { data, date } = useApp();
  const [newOrder, setNewOrder] = useState(false),
    [orderId, setOrderId] = useState<string | null>(null);
  const orders = data.orders.filter((o) => o.date === date && o.status !== 'cancelled');
  const delivered = orders.filter((o) => o.status === 'delivered').length,
    pending = orders.filter((o) => o.status === 'pending').length;
  const routes = data.plan.routes.filter((r) =>
    r.stops.some((s) => orders.some((o) => o.id === s.orderId)),
  );
  const distance = routes.reduce((s, r) => s + r.distanceKm, 0);
  const selectedOrder = data.orders.find((o) => o.id === orderId);
  function exportSummary() {
    downloadFile(
      `operasyon-ozeti-${date}.json`,
      JSON.stringify(
        {
          date,
          dataset: 'demo',
          plan_version: data.plan.version,
          orders: orders.length,
          delivered,
          pending,
          distance_km: distance,
          source: 'Örnek veriler; ölçülmüş optimizasyon sonucu değildir',
        },
        null,
        2,
      ),
    );
  }
  return (
    <div className="page-enter">
      <PageHeading
        title="Genel bakış"
        description="Teslimat operasyonunuzun bugününe yakından bakın."
      >
        <Button variant="secondary" icon={Download} onClick={exportSummary}>
          Raporu indir
        </Button>
        <Button icon={Plus} onClick={() => setNewOrder(true)}>
          Yeni sipariş
        </Button>
      </PageHeading>
      <div className="stats-grid">
        <Stat
          label="Toplam sipariş"
          value={number(orders.length)}
          icon={Package}
          note={`${pending} sipariş plan bekliyor`}
          spark={[10, 18, 15, 23, 20, 31, 27, 36]}
        />
        <Stat
          label="Tamamlanan teslimat"
          value={number(delivered)}
          icon={CircleCheck}
          note={`${orders.length ? Math.round((delivered / orders.length) * 100) : 0}% tamamlandı`}
          spark={[2, 2, 5, 5, 12, 12, 22, 32]}
        />
        <Stat
          label="Aktif araç"
          value={`${routes.length} / ${data.vehicles.length}`}
          icon={Truck}
          note="filonuz bugün hazır"
          spark={[13, 13, 22, 22, 22, 31, 31, 31]}
          color="purple"
        />
        <Stat
          label="Planlanan mesafe"
          value={km(distance)}
          icon={RouteIcon}
          note="örnek plan · tahmini yol"
          spark={[31, 26, 30, 20, 23, 13, 17, 9]}
          color="amber"
        />
      </div>
      <div className="dashboard-main">
        <section className="card map-card">
          <CardHeading
            title="Teslimat haritası"
            subtitle={`${routes.length} rota · ${orders.filter((o) => o.status !== 'pending').length} atanmış sipariş`}
            href="/rotalar"
            action="Planı görüntüle"
          />
          <DeliveryMap
            orders={orders}
            vehicles={data.vehicles}
            plan={{ ...data.plan, routes }}
            settings={data.settings}
            onOrder={setOrderId}
          />
          <div className="map-card-footer">
            <span>
              <span className="live-dot" />
              Yayımlanmış plan <strong>v{data.plan.version}</strong>
            </span>
            <span>
              <MapPin size={13} />
              {data.settings.depotName}
            </span>
          </div>
        </section>
        <section className="card delivery-chart">
          <CardHeading title="Teslimat durumu" subtitle="Günlük planınızın ilerlemesi" />
          <div
            className="delivery-ring"
            style={
              {
                '--complete': `${orders.length ? (delivered / orders.length) * 100 : 0}%`,
                '--assigned': `${orders.length ? (orders.filter((o) => o.status !== 'pending').length / orders.length) * 100 : 0}%`,
                ...(orders.length ? {} : { background: '#edf0e7' }),
              } as React.CSSProperties
            }
          >
            <div>
              <strong>
                {orders.length ? Math.round((delivered / orders.length) * 100) : 0}
                <small>%</small>
              </strong>
              <span>tamamlandı</span>
            </div>
          </div>
          <div className="chart-legend">
            <div>
              <span>
                <i className="legend-dot green" />
                Teslim edildi
              </span>
              <strong>{delivered}</strong>
            </div>
            <div>
              <span>
                <i className="legend-dot light-green" />
                Planlandı
              </span>
              <strong>{orders.filter((o) => o.status === 'planned').length}</strong>
            </div>
            <div>
              <span>
                <i className="legend-dot amber" />
                Plan bekliyor
              </span>
              <strong>{pending}</strong>
            </div>
          </div>
          <div className="chart-bottom">
            <span className="subtle-icon">
              <Clock3 size={16} />
            </span>
            <p>
              Bir sonraki adım
              <strong>
                {pending
                  ? `${pending} yeni siparişi rotalara ekleyin`
                  : 'Mevcut rotaları takip edin'}
              </strong>
            </p>
            <Link
              href={pending ? '/yeniden-planlama' : '/rotalar'}
              aria-label="Bir sonraki adıma git"
            >
              <ArrowRight size={18} />
            </Link>
          </div>
        </section>
      </div>
      {pending > 0 && (
        <div className="planning-prompt">
          <span className="prompt-icon">
            <Workflow size={22} />
          </span>
          <div>
            <strong>Gün değişir. Planınız uyum sağlar.</strong>
            <p>
              {pending} yeni siparişi, mevcut teslimat taahhütlerini koruyarak planınıza ekleyin.
            </p>
          </div>
          <Link className="button button-secondary" href="/yeniden-planlama">
            Yeniden planla <ArrowRight size={15} />
          </Link>
        </div>
      )}
      <div className="dashboard-bottom">
        <section className="card fleet-overview">
          <CardHeading
            title="Sahadaki araçlar"
            subtitle="Rota ve kapasite özeti"
            href="/filo"
            action="Filoyu yönet"
          />
          <div className="table-scroll">
            <table className="dashboard-fleet-table">
              <thead>
                <tr>
                  <th>Araç / sürücü</th>
                  <th>Rota durumu</th>
                  <th>Ağırlık kapasitesi</th>
                  <th>Mesafe</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.vehicles.map((v) => {
                  const r = routes.find((r) => r.vehicleId === v.id),
                    load = routeLoad(r, data.orders);
                  const done =
                    r?.stops.filter(
                      (s) => data.orders.find((o) => o.id === s.orderId)?.status === 'delivered',
                    ).length ?? 0;
                  return (
                    <tr key={v.id}>
                      <td>
                        <div className="vehicle-cell">
                          <span
                            className="vehicle-icon"
                            style={{ color: v.color, background: v.color + '12' }}
                          >
                            <Truck size={19} />
                          </span>
                          <span>
                            <strong>{v.plate}</strong>
                            <small>{v.driver}</small>
                          </span>
                        </div>
                      </td>
                      <td>
                        {r ? (
                          <div className="route-progress-label">
                            <span>
                              {done}
                              <span className="muted"> / {r.stops.length} teslimat</span>
                            </span>
                            <Progress value={(done / r.stops.length) * 100} color={v.color} />
                          </div>
                        ) : (
                          <Tag tone="neutral">Hazır</Tag>
                        )}
                      </td>
                      <td>
                        <div className="capacity-cell">
                          <span>
                            {number(load.kg)} <small>/ {number(v.capacityKg)} kg</small>
                          </span>
                          <Progress value={(load.kg / v.capacityKg) * 100} color={v.color} />
                        </div>
                      </td>
                      <td className="nowrap">{r ? km(r.distanceKm) : '—'}</td>
                      <td>
                        <Link
                          href={`/rotalar?vehicle=${v.id}`}
                          className="table-arrow"
                          aria-label={`${v.plate} rotasını aç`}
                        >
                          <ChevronRight size={17} />
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
        <section className="card activity-card">
          <CardHeading title="Son hareketler" subtitle="Çalışma alanınızdan güncellemeler" />
          <div className="activity-list">
            {[...data.activity]
              .sort((a, b) => b.at.localeCompare(a.at))
              .slice(0, 4)
              .map((a) => (
                <div className="activity-item" key={a.id}>
                  <span className={`activity-icon activity-${a.type}`}>
                    {a.type === 'success' ? <Check size={14} /> : <Package size={14} />}
                  </span>
                  <div>
                    <strong>{a.title}</strong>
                    <p>{a.detail}</p>
                    <small>{timeLabel(a.at)}</small>
                  </div>
                </div>
              ))}
          </div>
        </section>
      </div>
      {newOrder && <OrderForm onClose={() => setNewOrder(false)} />}{' '}
      {selectedOrder && <OrderDetails order={selectedOrder} onClose={() => setOrderId(null)} />}
    </div>
  );
}
