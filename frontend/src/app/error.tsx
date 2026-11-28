'use client';
import { useEffect } from 'react';
export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error('Uygulama hatası', error.digest ?? error.message);
  }, [error]);
  return (
    <div className="empty">
      <h1>Ekran yüklenemedi</h1>
      <p>Kaydedilmiş verileriniz korunur. Ekranı yeniden yükleyebilirsiniz.</p>
      <button className="button button-primary" onClick={reset}>
        Yeniden dene
      </button>
    </div>
  );
}
