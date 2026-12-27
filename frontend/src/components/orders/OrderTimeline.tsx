import { CheckCircle2, Circle, Clock, XCircle } from 'lucide-react';
import { cn } from '../../utils/format';

const STEPS = [
  { key: 'PLACED', label: 'Order Placed' },
  { key: 'ACCEPTED', label: 'Accepted' },
  { key: 'PREPARING', label: 'Preparing' },
  { key: 'OUT_FOR_DELIVERY', label: 'Out for Delivery' },
  { key: 'DELIVERED', label: 'Delivered' },
];

export function OrderTimeline({ status, etaMinutes }: { status: string; etaMinutes?: number | null }) {
  const normalized = status.toUpperCase();
  const isCancelled = normalized === 'CANCELLED';
  const currentIdx = STEPS.findIndex((s) => s.key === normalized);

  if (isCancelled) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
        <XCircle className="h-5 w-5 shrink-0 text-red-600" />
        <div>
          <div className="font-semibold">Order Cancelled</div>
          <div className="text-xs text-red-700">This order will not be fulfilled.</div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {etaMinutes != null && normalized !== 'DELIVERED' && (
        <div className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
          <Clock className="h-3.5 w-3.5" />
          Estimated delivery: ~{etaMinutes} mins
        </div>
      )}

      <ol className="space-y-3">
        {STEPS.map((step, idx) => {
          const isDone = currentIdx > idx || normalized === 'DELIVERED';
          const isCurrent = currentIdx === idx && normalized !== 'DELIVERED';

          return (
            <li key={step.key} className="flex items-center gap-3">
              {isDone ? (
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
              ) : isCurrent ? (
                <div className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-100">
                  <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-brand-500" />
                </div>
              ) : (
                <Circle className="h-5 w-5 shrink-0 text-[#D4CEC6]" />
              )}
              <span
                className={cn(
                  'text-sm',
                  isDone && 'font-medium text-ink',
                  isCurrent && 'font-semibold text-brand-600',
                  !isDone && !isCurrent && 'text-ink-muted'
                )}
              >
                {step.label}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
