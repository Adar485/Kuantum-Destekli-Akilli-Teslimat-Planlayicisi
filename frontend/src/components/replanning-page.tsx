'use client';
import Link from 'next/link';
import {
  ArrowRight,
  Check,
  CircleCheck,
  GitCompareArrows,
  LockKeyhole,
  Package,
  ShieldCheck,
  Truck,
} from 'lucide-react';
import { useApp } from './provider';
import { CardHeading, Empty, PageHeading, Tag } from './ui';
import { PlanningForm } from './planning-form';
import { km, number } from '@/lib/format';
export function ReplanningPage() {
  const { data, date } = useApp();
  const pending = data.orders.filter((o) => o.date === date && o.status === 'pending');
  const draft = data.draft;
  const before = data.plan.routes.reduce((n, r) => n + r.distanceKm, 0),
    after = draft?.routes.reduce((n, r) => n + r.distanceKm, 0);
  return (
    <div className="page-enter">
      <PageHeading
        eyebrow="UYARLANABİLİR PLANLAMA"
        title="Değişen güne, dengeli bir plan"
        description="Yeni siparişleri ekleyin. Mevcut teslimat sözlerini ve sürücü planlarını koruyun."
      >
        <Tag tone="green">
          <ShieldCheck size={13} />
          Taahhütleri koruyan planlama
        </Tag>
      </PageHeading>
      <div className="replan-layout">
        <section className="card replan-config">
          <CardHeading
            title="Yeniden planlama ayarları"
            subtitle={`Kaynak plan v${data.plan.version} · Veri sürümü ${data.revision}`}
          />
          <div className="replan-config-body">
            <PlanningForm />
          </div>
        </section>
        <div className="replan-content">
          <section className="card">
            <CardHeading
              title="Planınıza eklenecek siparişler"
              subtitle={`${pending.length} yeni sipariş mevcut rotalara yerleşmeyi bekliyor`}
              href="/siparisler"
              action="Siparişleri gör"
            />
            {pending.length ? (
              <div className="pending-orders">
                {pending.map((o) => (
                  <div className="pending-order" key={o.id}>
                    <span className="pending-package">
                      <Package size={18} />
                    </span>
                    <div>
                      <strong>{o.customer}</strong>
                      <p>
                        {o.externalId} · {o.district}
                      </p>
                    </div>
                    <div>
                      <strong>
                        {o.windowStart}–{o.windowEnd}
                      </strong>
                      <small>
                        {number(o.weightKg)} kg · {number(o.volumeM3, 2)} m³
                      </small>
                    </div>
                    {o.priority === 'high' && <Tag tone="amber">Öncelikli</Tag>}
                  </div>
                ))}
              </div>
            ) : (
              <div className="inline-empty">
                <CircleCheck size={20} />
                <span>
                  Plan bekleyen yeni sipariş yok. Mevcut planı yine de değerlendirebilirsiniz.
                </span>
              </div>
            )}
          </section>
          <section className="card comparison-card">
            <CardHeading
              title="Plan karşılaştırması"
              subtitle={
                draft
                  ? 'Önizleme sonucu · Gerçek optimizasyon performansı değildir'
                  : 'Sonuç hazır olduğunda önceki ve yeni plan burada karşılaştırılır'
              }
            />
            {draft ? (
              <>
                <div className="comparison-columns">
                  <div>
                    <span>Yayımlanan plan</span>
                    <h3>v{data.plan.version}</h3>
                    <dl>
                      <div>
                        <dt>Mesafe</dt>
                        <dd>{km(before)}</dd>
                      </div>
                      <div>
                        <dt>Rota sayısı</dt>
                        <dd>{data.plan.routes.length}</dd>
                      </div>
                      <div>
                        <dt>Atanmış sipariş</dt>
                        <dd>{data.plan.routes.reduce((n, r) => n + r.stops.length, 0)}</dd>
                      </div>
                    </dl>
                  </div>
                  <span className="comparison-arrow">
                    <ArrowRight size={20} />
                  </span>
                  <div className="comparison-new">
                    <span>Yeni taslak</span>
                    <h3>
                      v{draft.version}
                      <Tag tone={draft.validated ? 'green' : 'red'}>
                        {draft.validated ? 'Kısıt kontrolü geçti' : 'Kontrol gerekli'}
                      </Tag>
                    </h3>
                    <dl>
                      <div>
                        <dt>Mesafe</dt>
                        <dd>{km(after ?? 0)}</dd>
                      </div>
                      <div>
                        <dt>Rota sayısı</dt>
                        <dd>{draft.routes.length}</dd>
                      </div>
                      <div>
                        <dt>Araç ataması değişen eski müşteri</dt>
                        <dd>{draft.changedAssignments}</dd>
                      </div>
                    </dl>
                  </div>
                </div>
                <div className="comparison-footer">
                  <p>
                    Kaynak veri değiştiyse taslak yeniden oluşturulmalıdır. Mesafeler farklı tahmin
                    kaynakları kullanabilir; iyileşme iddiası çıkarılamaz.
                  </p>
                  <Link className="button button-primary" href="/rotalar">
                    Taslağı incele <ArrowRight size={15} />
                  </Link>
                </div>
              </>
            ) : (
              <Empty
                icon={GitCompareArrows}
                title="Alternatif planınızı oluşturalım"
                description="Soldan değişiklik bütçesini ve yöntemi belirleyerek plan önizlemesini başlatın."
              />
            )}
          </section>
          <section className="how-it-works">
            <h3>Planınız nasıl korunur?</h3>
            <div>
              <span>
                <LockKeyhole size={18} />
              </span>
              <div>
                <strong>Sahaya verilmiş sözler sabit kalır</strong>
                <p>Teslim edilmiş ve kilitli duraklar yer değiştirmez.</p>
              </div>
            </div>
            <div>
              <span>
                <Truck size={18} />
              </span>
              <div>
                <strong>Değişiklikler sınır içinde tutulur</strong>
                <p>Eski müşteri araç atamaları için belirlediğiniz bütçe esas alınır.</p>
              </div>
            </div>
            <div>
              <span>
                <Check size={18} />
              </span>
              <div>
                <strong>Sonuç hemen aktif plan olmaz</strong>
                <p>
                  Güncel sürüm ve kısıtlar kontrol edildikten sonra sizin onayınızla yayımlanır.
                </p>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
