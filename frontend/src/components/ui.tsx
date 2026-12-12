'use client';
import {
  useEffect,
  useId,
  useRef,
  cloneElement,
  isValidElement,
  type ReactElement,
  type ReactNode,
  type ButtonHTMLAttributes,
} from 'react';
import { createPortal } from 'react-dom';
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  CircleAlert,
  Inbox,
  LoaderCircle,
  X,
  type LucideIcon,
} from 'lucide-react';
import Link from 'next/link';
export function Button({
  children,
  variant = 'primary',
  icon: Icon,
  loading = false,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  icon?: LucideIcon;
  loading?: boolean;
}) {
  return (
    <button
      {...props}
      disabled={props.disabled || loading}
      className={`button button-${variant} ${props.className ?? ''}`}
    >
      {loading ? <LoaderCircle size={16} className="spin" /> : Icon ? <Icon size={16} /> : null}
      {children}
    </button>
  );
}
export function IconButton({
  icon: Icon,
  label,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button
      {...props}
      aria-label={label}
      title={label}
      className={`icon-button ${props.className ?? ''}`}
    >
      <Icon size={18} />
    </button>
  );
}
export function Tag({
  children,
  tone = 'neutral',
  dot = false,
}: {
  children: ReactNode;
  tone?: 'green' | 'amber' | 'purple' | 'neutral' | 'red' | 'blue';
  dot?: boolean;
}) {
  return (
    <span className={`tag tag-${tone}`}>
      {dot && <span className="status-dot" />}
      {children}
    </span>
  );
}
export function PageHeading({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="heading-actions">{children}</div>
    </div>
  );
}
export function CardHeading({
  title,
  subtitle,
  href,
  action,
  children,
}: {
  title: string;
  subtitle?: string;
  href?: string;
  action?: string;
  children?: ReactNode;
}) {
  return (
    <div className="card-heading">
      <div>
        <h2>{title}</h2>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {href ? (
        <Link className="text-link" href={href}>
          {action ?? 'Tümünü gör'}
          <ChevronRight size={15} />
        </Link>
      ) : (
        children
      )}
    </div>
  );
}
export function Empty({
  title,
  description,
  children,
  icon: Icon = Inbox,
}: {
  title: string;
  description: string;
  children?: ReactNode;
  icon?: LucideIcon;
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <Icon size={26} />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
      {children}
    </div>
  );
}
export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div className="error-note" role="alert">
      <CircleAlert size={17} />
      <div>{children}</div>
    </div>
  );
}
export function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
}) {
  const labelId = useId();
  return (
    <label className="field">
      <span id={labelId}>{label}</span>
      {isValidElement(children) && typeof children.type === 'string'
        ? cloneElement(children as ReactElement<{ 'aria-labelledby'?: string }>, {
            'aria-labelledby': labelId,
          })
        : children}
      {hint && <small>{hint}</small>}
    </label>
  );
}
export function Progress({ value, color = 'var(--green)' }: { value: number; color?: string }) {
  return (
    <div
      className="progress-track"
      role="progressbar"
      aria-valuenow={Math.round(value)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span style={{ width: `${Math.min(100, Math.max(0, value))}%`, background: color }} />
    </div>
  );
}
export function Modal({
  title,
  description,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  const id = useId();
  useEffect(() => {
    closeRef.current = onClose;
  }, [onClose]);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const scroll = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const shell = document.querySelector<HTMLElement>('.app-shell');
    const wasInert = shell?.inert ?? false;
    if (shell) shell.inert = true;
    ref.current?.focus();
    const handler = (e: KeyboardEvent) => {
      const dialogs = document.querySelectorAll('[data-app-modal]');
      if (dialogs[dialogs.length - 1] !== ref.current) return;
      if (e.key === 'Escape') closeRef.current();
      if (e.key === 'Tab') {
        const els = Array.from(
          ref.current?.querySelectorAll<HTMLElement>(
            'button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea,a[href],[tabindex="0"]',
          ) ?? [],
        ).filter((el) => el.getClientRects().length > 0);
        const first = els[0],
          last = els.at(-1);
        if (
          e.shiftKey &&
          (document.activeElement === first || document.activeElement === ref.current)
        ) {
          e.preventDefault();
          last?.focus();
        } else if (
          !e.shiftKey &&
          (document.activeElement === last || document.activeElement === ref.current)
        ) {
          e.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener('keydown', handler);
    return () => {
      document.body.style.overflow = scroll;
      if (shell) shell.inert = wasInert;
      document.removeEventListener('keydown', handler);
      previous?.focus();
    };
  }, []);
  return createPortal(
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className={`modal ${wide ? 'modal-wide' : ''}`}
        data-app-modal
        role="dialog"
        aria-modal="true"
        aria-labelledby={id}
        ref={ref}
        tabIndex={-1}
      >
        <header className="modal-header">
          <div>
            <h2 id={id}>{title}</h2>
            {description && <p>{description}</p>}
          </div>
          <IconButton icon={X} label="Pencereyi kapat" onClick={onClose} />
        </header>
        {children}
      </div>
    </div>,
    document.body,
  );
}
export function CheckRow({ children, checked = true }: { children: ReactNode; checked?: boolean }) {
  return (
    <span className={`check-row ${checked ? '' : 'muted'}`}>
      <Check size={15} />
      {children}
    </span>
  );
}
export function Stat({
  label,
  value,
  icon: Icon,
  note,
  trend,
  spark,
  color = 'green',
}: {
  label: string;
  value: string;
  icon: LucideIcon;
  note: string;
  trend?: string;
  spark?: number[];
  color?: string;
}) {
  return (
    <div className="stat-card">
      <div className="stat-label">
        <span>{label}</span>
        <Icon size={17} />
      </div>
      <div className="stat-value">
        {value}
        {spark && (
          <svg viewBox="0 0 100 38" aria-hidden="true" className={`spark spark-${color}`}>
            <polyline
              points={spark.map((v, i) => `${i * (100 / (spark.length - 1))},${38 - v}`).join(' ')}
              fill="none"
              stroke="currentColor"
              strokeWidth="2.3"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        )}
      </div>
      <div className="stat-note">
        {trend && (
          <span>
            <ArrowUpRight size={13} />
            {trend}
          </span>
        )}
        {note}
      </div>
    </div>
  );
}
