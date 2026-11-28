import Papa from 'papaparse';
import { validateOrder } from './domain';
import type { Order } from './types';
export const CSV_COLUMNS = [
  'externalId',
  'customer',
  'address',
  'district',
  'lat',
  'lng',
  'weightKg',
  'volumeM3',
  'serviceMinutes',
  'windowStart',
  'windowEnd',
  'date',
] as const;
export interface ImportRow {
  line: number;
  data: ReturnType<typeof validateOrder>;
  raw: Record<string, string>;
}
export function parseOrderCsv(
  text: string,
  existing: Order[],
): { rows: ImportRow[]; errors: string[] } {
  const parsed = Papa.parse<Record<string, string>>(text.replace(/^\uFEFF/, ''), {
    header: true,
    skipEmptyLines: 'greedy',
    transformHeader: (h) => h.trim(),
    delimitersToGuess: [',', ';', '\t'],
  });
  const fields = parsed.meta.fields ?? [];
  const missing = CSV_COLUMNS.filter((c) => !fields.includes(c));
  if (missing.length) return { rows: [], errors: [`Eksik sütunlar: ${missing.join(', ')}`] };
  if (parsed.data.length > 500)
    return { rows: [], errors: ['Tek seferde en fazla 500 sipariş aktarılabilir.'] };
  const seen = [...existing];
  const rows = parsed.data.map((raw, i) => {
    const input = {
      ...raw,
      lat: Number(raw.lat),
      lng: Number(raw.lng),
      weightKg: Number(raw.weightKg),
      volumeM3: Number(raw.volumeM3),
      serviceMinutes: Number(raw.serviceMinutes),
      locationVerified: false,
      priority: 'normal',
    };
    const data = validateOrder(input, seen);
    if (data.success)
      seen.push({ ...data.data, id: `csv-${i}`, status: 'pending', packageLocation: 'depot' });
    return { line: i + 2, data, raw };
  });
  return { rows, errors: parsed.errors.map((e) => `Satır ${(e.row ?? 0) + 2}: ${e.message}`) };
}
export function orderCsvTemplate(date: string) {
  return Papa.unparse(
    [
      {
        externalId: 'SIP-ORNEK-01',
        customer: 'Örnek Müşteri',
        address: 'Hasanpaşa Mahallesi, Kadıköy',
        district: 'Kadıköy',
        lat: 40.995,
        lng: 29.043,
        weightKg: 12,
        volumeM3: 0.12,
        serviceMinutes: 5,
        windowStart: '09:00',
        windowEnd: '17:00',
        date,
      },
    ],
    { columns: [...CSV_COLUMNS] },
  );
}
export function exportOrdersCsv(orders: Order[]) {
  return (
    '\uFEFF' +
    Papa.unparse(
      orders.map((o) => Object.fromEntries(CSV_COLUMNS.map((k) => [k, o[k]]))),
      { escapeFormulae: true },
    )
  );
}
