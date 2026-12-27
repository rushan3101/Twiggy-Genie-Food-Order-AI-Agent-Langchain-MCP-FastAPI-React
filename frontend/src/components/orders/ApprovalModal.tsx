import { AlertTriangle, Check, ShieldCheck, X } from 'lucide-react';
import type { OrderPreview } from '../../types/order';
import { formatINR } from '../../utils/format';

interface ApprovalModalProps {
  preview: OrderPreview | null;
  submitting: boolean;
  onApprove: () => void;
  onReject: () => void;
}

export function ApprovalModal({
  preview,
  submitting,
  onApprove,
  onReject,
}: ApprovalModalProps) {
  const isHighValue = Boolean(preview?.requires_extra_approval || (preview && preview.total > 2000));

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="approval-modal-title"
    >
      <div className="w-full max-w-sm overflow-hidden rounded-2xl border border-border-subtle bg-white shadow-xl">
        <div className="flex items-center gap-3 px-5 py-4">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h3 id="approval-modal-title" className="text-base font-bold text-ink">
              Order Approval
            </h3>
            <p className="text-xs text-ink-muted">
              {preview
                ? `Approve placing your order for ${formatINR(preview.total)}?`
                : 'Approve placing this order?'}
            </p>
          </div>
        </div>

        {isHighValue && (
          <div className="mx-5 mb-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <span>High-value order (above ₹2,000) requires explicit approval.</span>
          </div>
        )}

        <div className="flex items-center gap-3 border-t border-border-subtle bg-[#FAF8F5] px-5 py-3.5">
          <button
            type="button"
            disabled={submitting}
            onClick={onReject}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-border-subtle bg-white px-4 py-2 text-sm font-semibold text-ink transition hover:bg-[#F5F1EC] disabled:opacity-50"
          >
            <X className="h-4 w-4" />
            Reject
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={onApprove}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-600 disabled:opacity-50"
          >
            <Check className="h-4 w-4" />
            Approve
          </button>
        </div>
      </div>
    </div>
  );
}
