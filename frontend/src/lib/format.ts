export const number = (value: number, digits = 0) =>
  new Intl.NumberFormat('tr-TR', { maximumFractionDigits: digits }).format(value);
export const km = (value: number) => `${number(value, 1)} km`;
export const duration = (minutes: number) =>
  minutes < 60
    ? `${Math.round(minutes)} dk`
    : `${Math.floor(minutes / 60)} sa ${Math.round(minutes % 60)} dk`;
export const dateLabel = (value: string) =>
  new Intl.DateTimeFormat('tr-TR', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Europe/Istanbul',
  }).format(new Date(`${value}T12:00:00+03:00`));
export const timeLabel = (value: string) =>
  new Intl.DateTimeFormat('tr-TR', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Europe/Istanbul',
  }).format(new Date(value));
export const initials = (name: string) =>
  name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0])
    .join('')
    .toLocaleUpperCase('tr-TR');
export function downloadFile(name: string, content: BlobPart, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export const uid = (prefix: string) => `${prefix}-${crypto.randomUUID()}`;
export function clockMinutes(time: string) {
  const [h, m] = time.split(':').map(Number);
  return h * 60 + m;
}
export function clockText(minutes: number) {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(Math.round(minutes % 60)).padStart(2, '0')}`;
}
