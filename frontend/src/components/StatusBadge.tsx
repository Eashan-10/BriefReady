import type { Status } from '../types';

const STATUS_META: Record<Status, { symbol: string; className: string }> = {
  Confirmed: { symbol: '✓', className: 'status-confirmed' },
  Unclear: { symbol: '?', className: 'status-unclear' },
  Missing: { symbol: '○', className: 'status-missing' },
};

export default function StatusBadge({ status }: { status: Status }) {
  const meta = STATUS_META[status];
  return <span className={`status-badge ${meta.className}`}><b>{meta.symbol}</b>{status}</span>;
}
