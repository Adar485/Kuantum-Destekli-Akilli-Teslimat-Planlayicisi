'use client';
import { useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileUp,
  MapPin,
  Package,
  Pencil,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { useApp } from './provider';
import { Button, Empty, IconButton, Modal, PageHeading, Tag } from './ui';
import { CsvImport, OrderDetails, OrderForm, orderLabels, orderTones } from './order-forms';
import { downloadFile, number } from '@/lib/format';
import { exportOrdersCsv } from '@/lib/csv';
import type { Order, OrderStatus } from '@/lib/types';
export function OrdersPage() {
  const { data, date, cancelOrder, toast } = useApp();
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get('q') ?? '');
  const [tab, setTab] = useState<OrderStatus | 'all'>('all'),
    [page, setPage] = useState(1),
    [district, setDistrict] = useState('all'),
    [filterOpen, setFilterOpen] = useState(false);
  const [selected, setSelected] = useState<string[]>([]),
    [detail, setDetail] = useState<Order | null>(null),
    [form, setForm] = useState<Order | 'new' | null>(null),
    [importing, setImporting] = useState(false),
    [cancel, setCancel] = useState<Order | null>(null);
  const dayOrders = data.orders.filter((o) => o.date === date && o.status !== 'cancelled');
  const filtered = useMemo(
    () =>
      data.orders.filter(
        (o) =>
          o.date === date &&
          o.status !== 'cancelled' &&
          (tab === 'all' || o.status === tab) &&
          (district === 'all' || o.district === district) &&
          `${o.externalId} ${o.customer} ${o.address} ${o.district}`
            .toLocaleLowerCase('tr-TR')
            .includes(query.toLocaleLowerCase('tr-TR')),
      ),
    [data.orders, date, tab, district, query],
  );
  const pages = Math.max(1, Math.ceil(filtered.length / 10)),
    current = Math.min(page, pages);
  const rows = filtered.slice((current - 1) * 10, current * 10);
  const allChecked = rows.length > 0 && rows.every((o) => selected.includes(o.id));
  const details = detail ? data.orders.find((o) => o.id === detail.id) : null;
  function exportCsv() {
    const list = selected.length ? filtered.filter((o) => selected.includes(o.id)) : filtered;
    downloadFile(`siparisler-${date}.csv`, exportOrdersCsv(list), 'text/csv;charset=utf-8');
    toast(`${list.length} sipariş dışa aktarıldı.`);
  }
  return (
    <div className="page-enter">
      <PageHeading
        title="Siparişler"
        description="Her teslimatın başlangıcı. Siparişlerinizi ekleyin, düzenleyin ve takip edin."
      >
        <Button variant="secondary" icon={FileUp} onClick={() => setImporting(true)}>
          CSV içe aktar
        </Button>
        <Button icon={Plus} onClick={() => setForm('new')}>
          Yeni sipariş
        </Button>
      </PageHeading>
      <div className="mini-summary">
        <span>
          <Package size={17} />
          <strong>{dayOrders.length}</strong> toplam sipariş
        </span>
        <span>
          <i className="legend-dot amber" />
          <strong>{dayOrders.filter((o) => o.status === 'pending').length}</strong> plan bekliyor
        </span>
        <span>
          <i className="legend-dot green" />
          <strong>{dayOrders.filter((o) => o.status === 'delivered').length}</strong> teslim edildi
        </span>
      </div>
      <section className="card orders-card">
        <div className="tabs-row">
          {(
            [
              'all',
              'pending',
              'planned',
              'loaded',
              'deferred',
              'delivered',
              'unserviceable',
            ] as const
          ).map((t) => (
            <button
              key={t}
              className={`tab ${tab === t ? 'active' : ''}`}
              onClick={() => {
                setTab(t);
                setPage(1);
                setSelected([]);
              }}
            >
              {t === 'all' ? 'Tüm siparişler' : orderLabels[t]}
              <span>
                {t === 'all' ? dayOrders.length : dayOrders.filter((o) => o.status === t).length}
              </span>
            </button>
          ))}
        </div>
        <div className="table-toolbar">
          <div className="search-input">
            <Search size={17} />
            <input
              aria-label="Siparişlerde ara"
              placeholder="Sipariş, müşteri veya adres ara..."
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
                setSelected([]);
              }}
            />
            {query && <IconButton icon={X} label="Aramayı temizle" onClick={() => setQuery('')} />}
          </div>
          <div className="toolbar-actions">
            <Button
              variant="secondary"
              icon={SlidersHorizontal}
              onClick={() => setFilterOpen((s) => !s)}
            >
              Filtrele{district !== 'all' && <span className="filter-count">1</span>}
            </Button>
            <Button
              variant="secondary"
              icon={Download}
              disabled={!filtered.length}
              onClick={exportCsv}
            >
              {selected.length ? `${selected.length} seçili` : 'Dışa aktar'}
            </Button>
          </div>
        </div>
        {filterOpen && (
          <div className="filters-panel">
            <label>
              İlçe{' '}
              <select
                value={district}
                onChange={(e) => {
                  setDistrict(e.target.value);
                  setPage(1);
                }}
              >
                <option value="all">Tüm ilçeler</option>
                {[...new Set(dayOrders.map((o) => o.district))].sort().map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </select>
            </label>
            <button
              className="text-link"
              onClick={() => {
                setDistrict('all');
                setQuery('');
                setPage(1);
              }}
            >
              Filtreleri temizle
            </button>
          </div>
        )}
        {rows.length ? (
          <>
            <div className="table-scroll">
              <table className="orders-table">
                <thead>
                  <tr>
                    <th>
                      <input
                        type="checkbox"
                        aria-label="Bu sayfadaki tüm siparişleri seç"
                        checked={allChecked}
                        onChange={() =>
                          setSelected((s) =>
                            allChecked
                              ? s.filter((id) => !rows.some((o) => o.id === id))
                              : [...new Set([...s, ...rows.map((o) => o.id)])],
                          )
                        }
                      />
                    </th>
                    <th>Sipariş / müşteri</th>
                    <th>Teslimat adresi</th>
                    <th>Paket</th>
                    <th>Zaman aralığı</th>
                    <th>Durum</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((o) => (
                    <tr key={o.id} className={selected.includes(o.id) ? 'row-selected' : ''}>
                      <td>
                        <input
                          type="checkbox"
                          aria-label={`${o.externalId} siparişini seç`}
                          checked={selected.includes(o.id)}
                          onChange={() =>
                            setSelected((s) =>
                              s.includes(o.id) ? s.filter((i) => i !== o.id) : [...s, o.id],
                            )
                          }
                        />
                      </td>
                      <td>
                        <button className="order-name" onClick={() => setDetail(o)}>
                          <strong>
                            {o.externalId}
                            {o.priority === 'high' && (
                              <span className="priority-dot" title="Yüksek öncelik" />
                            )}
                          </strong>
                          <small>{o.customer}</small>
                        </button>
                      </td>
                      <td className="address-cell">
                        <span>
                          <MapPin size={13} />
                          {o.district}
                        </span>
                        <small>{o.address}</small>
                        {!o.locationVerified && (
                          <span className="coordinate-warning">Konum doğrulaması gerekli</span>
                        )}
                      </td>
                      <td className="nowrap">
                        <strong className="normal-weight">{number(o.weightKg, 2)} kg</strong>
                        <small className="block muted">{number(o.volumeM3, 2)} m³</small>
                      </td>
                      <td className="nowrap">
                        {o.windowStart} – {o.windowEnd}
                      </td>
                      <td>
                        <Tag tone={orderTones[o.status]} dot>
                          {orderLabels[o.status]}
                        </Tag>
                      </td>
                      <td>
                        <div className="row-actions">
                          <IconButton
                            icon={Eye}
                            label={`${o.externalId} ayrıntıları`}
                            onClick={() => setDetail(o)}
                          />
                          {['pending', 'planned', 'deferred'].includes(o.status) && (
                            <>
                              {o.status === 'pending' && (
                                <IconButton
                                  icon={Pencil}
                                  label={`${o.externalId} düzenle`}
                                  onClick={() => setForm(o)}
                                />
                              )}
                              <IconButton
                                icon={X}
                                label={`${o.externalId} iptal et`}
                                onClick={() => setCancel(o)}
                              />
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination">
              <span>
                {filtered.length} siparişten {(current - 1) * 10 + 1}–
                {Math.min(current * 10, filtered.length)} gösteriliyor
              </span>
              <div>
                <IconButton
                  icon={ChevronLeft}
                  label="Önceki sayfa"
                  disabled={current === 1}
                  onClick={() => setPage((p) => p - 1)}
                />
                {Array.from({ length: pages }, (_, i) => (
                  <button
                    key={i}
                    className={`page-number ${current === i + 1 ? 'active' : ''}`}
                    aria-label={`Sayfa ${i + 1}`}
                    aria-current={current === i + 1 ? 'page' : undefined}
                    onClick={() => setPage(i + 1)}
                  >
                    {i + 1}
                  </button>
                ))}
                <IconButton
                  icon={ChevronRight}
                  label="Sonraki sayfa"
                  disabled={current === pages}
                  onClick={() => setPage((p) => p + 1)}
                />
              </div>
            </div>
          </>
        ) : (
          <Empty
            title="Sipariş bulunamadı"
            description={
              dayOrders.length
                ? 'Arama veya filtreleri değiştirerek tekrar deneyin.'
                : 'Seçilen gün için ilk siparişinizi ekleyin.'
            }
          >
            <Button variant="secondary" icon={Plus} onClick={() => setForm('new')}>
              Sipariş ekle
            </Button>
          </Empty>
        )}
      </section>
      {form && (
        <OrderForm order={form === 'new' ? undefined : form} onClose={() => setForm(null)} />
      )}{' '}
      {importing && <CsvImport onClose={() => setImporting(false)} />}{' '}
      {details && (
        <OrderDetails
          order={details}
          onClose={() => setDetail(null)}
          onEdit={() => {
            setForm(details);
            setDetail(null);
          }}
        />
      )}
      {cancel && (
        <Modal
          title="Sipariş iptal edilip silinsin mi"
          description={`${cancel.externalId} · ${cancel.customer}`}
          onClose={() => setCancel(null)}
        >
          <div className="modal-body">
            <p>Bu sipariş planlama listesinden çıkarılacak. Diğer siparişler etkilenmez.</p>
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setCancel(null)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              onClick={async () => {
                try {
                  await cancelOrder(cancel.id);
                  setCancel(null);
                } catch (e) {
                  toast((e as Error).message, 'error');
                }
              }}
            >
              Siparişi iptal et
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
