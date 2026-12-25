'use client';
import { useEffect, useMemo, useState } from 'react';

/*
 * Giriş ekranının sağ paneli. Sistemin nasıl çalıştığını anlatan bir görselleştirmedir;
 * gösterilen rotalar ve akış örnektir, canlı operasyon verisi değildir.
 */

const COLS = 10,
  ROWS = 5,
  W = 800,
  H = 330;

function rand(seed: number) {
  const x = Math.sin(seed * 12.9898) * 43758.5453;
  return x - Math.floor(x);
}

type Point = { x: number; y: number };

function useNodes() {
  return useMemo(() => {
    const nodes: Point[][] = [];
    for (let r = 0; r < ROWS; r++) {
      const row: Point[] = [];
      for (let c = 0; c < COLS; c++) {
        row.push({
          x: 40 + (c * (W - 80)) / (COLS - 1) + (rand(r * 31 + c) - 0.5) * 34,
          y: 30 + (r * (H - 60)) / (ROWS - 1) + (rand(r * 17 + c * 7 + 3) - 0.5) * 30,
        });
      }
      nodes.push(row);
    }
    return nodes;
  }, []);
}

// Grid koordinatlarıyla (satır, sütun) tanımlı turlar; hepsi depodan (2, 1) başlayıp döner.
const TOURS: [number, number][][] = [
  [[2, 1], [1, 2], [0, 4], [1, 6], [0, 8], [2, 8], [3, 6], [4, 4], [3, 2], [2, 1]],
  [[2, 1], [1, 2], [0, 4], [0, 8], [1, 6], [2, 8], [3, 6], [4, 4], [3, 2], [2, 1]],
  [[2, 1], [0, 4], [3, 2], [1, 6], [4, 4], [0, 8], [3, 6], [2, 8], [1, 2], [2, 1]],
  [[2, 1], [1, 2], [3, 2], [0, 4], [4, 4], [1, 6], [3, 6], [0, 8], [2, 8], [2, 1]],
];
const CHOSEN = [0, 1];
const STOPS: [number, number][] = [
  [1, 2],
  [0, 4],
  [1, 6],
  [0, 8],
  [2, 8],
  [3, 6],
  [4, 4],
  [3, 2],
];

const STEPS = [
  ['VERİ', 'Siparişler ve araçlar anlık görüntüye alındı'],
  ['OSRM', 'Yol mesafesi ve süre matrisi hazırlandı'],
  ['GRUP', 'Kısa tur üzerinde 4 siparişlik gruplar oluşturuldu'],
  ['QAOA', 'Grup 16 kübitlik devreyle örneklendi'],
  ['SEÇİM', 'Ölçülen uygulanabilir sıralardan en kısası seçildi'],
  ['DOĞRULAMA', 'Kapasite ve zaman pencereleri doğrulandı'],
  ['TASLAK', 'Plan yönetici onayına sunuldu'],
];

function clock(date: Date) {
  return new Intl.DateTimeFormat('tr-TR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZone: 'Europe/Istanbul',
  }).format(date);
}

export function LoginShowcase() {
  const nodes = useNodes();
  const [now, setNow] = useState<Date | null>(null);
  const [cycle, setCycle] = useState(0);
  const [feed, setFeed] = useState<{ step: number; time: string }[]>([]);

  useEffect(() => {
    const tick = () => setNow(new Date());
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let step = 0;
    const push = () => {
      const time = clock(new Date());
      const entry = { step: step % STEPS.length, time };
      const first = step === 0;
      setFeed((f) => (first ? [entry] : [entry, ...f].slice(0, 4)));
      step += 1;
      if (step % STEPS.length === 0) setCycle((c) => c + 1);
    };
    push();
    if (reduce) return;
    const t = setInterval(push, 1700);
    return () => clearInterval(t);
  }, []);

  const pt = ([r, c]: [number, number]) => nodes[r][c];
  const path = (tour: [number, number][]) =>
    tour.map((p, i) => `${i ? 'L' : 'M'}${pt(p).x.toFixed(1)} ${pt(p).y.toFixed(1)}`).join(' ');
  const chosen = CHOSEN[cycle % CHOSEN.length];
  const depot = pt([2, 1]);

  return (
    <aside className="showcase" aria-label="Sistemin çalışma biçimini anlatan görsel">
      <div className="showcase-glow" aria-hidden="true" />
      <header className="showcase-top">
        <span className="showcase-live">
          <i aria-hidden="true" />
          ROTA AĞI · ELAZIĞ
        </span>
        <time className="showcase-clock">{now ? clock(now) : '--:--:--'}</time>
      </header>

      <section className="showcase-card showcase-map">
        <div className="showcase-map-head">
          <div>
            <h2>Rota süperpozisyonu</h2>
            <p>Olası turlar birlikte değerlendirilir, ölçümle en kısası seçilir.</p>
          </div>
          <span className="showcase-chip">p = 2 · 16 kübit</span>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Aday rotalar ve seçilen rota animasyonu">
          <defs>
            <linearGradient id="sc-route" x1="0" x2="1">
              <stop offset="0" stopColor="#ffb347" />
              <stop offset="1" stopColor="#ff7a59" />
            </linearGradient>
            <filter id="sc-soft" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="5" />
            </filter>
          </defs>
          <g className="sc-streets">
            {nodes.map((row, r) =>
              row.map((n, c) => (
                <g key={`${r}-${c}`}>
                  {c + 1 < COLS && <line x1={n.x} y1={n.y} x2={row[c + 1].x} y2={row[c + 1].y} />}
                  {r + 1 < ROWS && (
                    <line x1={n.x} y1={n.y} x2={nodes[r + 1][c].x} y2={nodes[r + 1][c].y} />
                  )}
                  <circle cx={n.x} cy={n.y} r={1.8} />
                </g>
              )),
            )}
          </g>
          <g className="sc-candidates">
            {TOURS.map((t, i) =>
              i === chosen ? null : (
                <path key={i} d={path(t)} style={{ animationDelay: `${i * 0.45}s` }} />
              ),
            )}
          </g>
          <g key={cycle}>
            <path className="sc-chosen-glow" d={path(TOURS[chosen])} filter="url(#sc-soft)" pathLength={1} />
            <path className="sc-chosen" d={path(TOURS[chosen])} pathLength={1} />
          </g>
          {STOPS.map((s, i) => (
            <g key={i} className="sc-stop" style={{ animationDelay: `${0.4 + i * 0.18}s` }}>
              <circle cx={pt(s).x} cy={pt(s).y} r={9} className="sc-stop-halo" />
              <circle cx={pt(s).x} cy={pt(s).y} r={4.5} />
            </g>
          ))}
          <rect x={depot.x - 8} y={depot.y - 8} width={16} height={16} rx={4} className="sc-depot" />
        </svg>
        <div className="showcase-legend">
          <span>
            <i className="lg-depot" />
            Depo
          </span>
          <span>
            <i className="lg-candidate" />
            Aday rota
          </span>
          <span>
            <i className="lg-chosen" />
            Seçilen rota
          </span>
        </div>
      </section>

      <div className="showcase-widgets">
        <section className="showcase-card">
          <h3>Kübit bütçesi</h3>
          <div className="sc-qubits" aria-label="16 kübitlik grup">
            {Array.from({ length: 16 }, (_, i) => (
              <i key={i} style={{ animationDelay: `${i * 0.08}s` }} />
            ))}
          </div>
          <p>
            <strong>16</strong> kübit · grupta 4 sipariş
          </p>
        </section>
        <section className="showcase-card">
          <h3>QAOA devresi</h3>
          <svg className="sc-wave" viewBox="0 0 120 34" preserveAspectRatio="none" aria-hidden="true">
            <path d="M0 17 C 15 2, 25 2, 40 17 S 65 32, 80 17 S 105 2, 120 17" />
            <path d="M0 17 C 15 32, 25 32, 40 17 S 65 2, 80 17 S 105 32, 120 17" className="alt" />
          </svg>
          <p>Maliyet ve karıştırıcı katmanları</p>
        </section>
        <section className="showcase-card">
          <h3>Çözücüler</h3>
          <ul className="sc-solvers">
            <li>PyVRP</li>
            <li>QAOA benzetimi</li>
            <li>IBM Quantum</li>
          </ul>
        </section>
        <section className="showcase-card sc-check">
          <h3>Bağımsız doğrulama</h3>
          <svg viewBox="0 0 36 36" aria-hidden="true">
            <circle cx="18" cy="18" r="14" className="track" />
            <circle cx="18" cy="18" r="14" className="ring" pathLength={1} />
            <path d="M12 18.5l4 4 8-9" className="tick" />
          </svg>
          <p>Her plan yayından önce denetlenir</p>
        </section>
      </div>

      <section className="showcase-card showcase-feed">
        <h3>
          Planlama akışı <small>örnek</small>
        </h3>
        <ol aria-live="off">
          {feed.map((e, i) => (
            <li key={`${e.time}-${e.step}-${i}`} className={i === 0 ? 'fresh' : undefined}>
              <time>{e.time}</time>
              <span className="sc-tag">{STEPS[e.step][0]}</span>
              <span>{STEPS[e.step][1]}</span>
            </li>
          ))}
        </ol>
      </section>
    </aside>
  );
}
