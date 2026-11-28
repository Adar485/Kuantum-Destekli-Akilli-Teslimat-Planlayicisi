import Link from 'next/link';
export default function NotFound() {
  return (
    <div className="empty">
      <span className="eyebrow">404</span>
      <h1>Bu durak bulunamadı</h1>
      <p>Aradığınız sayfa taşınmış veya adresi değişmiş olabilir.</p>
      <Link className="button button-primary" href="/">
        Genel bakışa dön
      </Link>
    </div>
  );
}
