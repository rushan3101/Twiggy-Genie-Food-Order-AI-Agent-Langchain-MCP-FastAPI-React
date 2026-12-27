import { ShoppingBag, Store, X } from 'lucide-react';
import { useAppState } from '../../contexts/AppStateContext';
import { formatINR } from '../../utils/format';

interface CartPanelProps {
  onPreviewCheckout: () => void;
  disabled?: boolean;
  onClose?: () => void;
}

export function CartPanel({ onPreviewCheckout, disabled = false, onClose }: CartPanelProps) {
  const { cart } = useAppState();
  const isEmpty = cart.items.length === 0;

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center justify-between border-b border-border-subtle px-5 py-4">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4.5 w-4.5 text-brand-500" />
          <h2 className="text-[15px] font-semibold text-ink">Live Cart</h2>
          {cart.total_items > 0 && (
            <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-600">
              {cart.total_items}
            </span>
          )}
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close cart"
            className="rounded-lg p-1.5 text-ink-muted hover:bg-[#F5F1EC] hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-4">
        {isEmpty ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F6F3EE] text-ink-muted">
              <ShoppingBag className="h-6 w-6" />
            </div>
            <p className="text-sm font-medium text-ink">Your cart is empty</p>
            <p className="mt-1 max-w-[210px] text-xs leading-relaxed text-ink-muted">
              Ask Twiggy Genie to discover dishes and add them to your cart. Updates appear here automatically.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {cart.restaurant_name && (
              <div className="flex items-center gap-2 rounded-xl border border-border-subtle bg-[#FAF8F5] px-3 py-2.5">
                <Store className="h-4 w-4 shrink-0 text-brand-500" />
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-ink">{cart.restaurant_name}</div>
                  {cart.restaurant_id && (
                    <div className="text-[11px] text-ink-muted">ID: {cart.restaurant_id}</div>
                  )}
                </div>
              </div>
            )}

            <ul className="divide-y divide-border-subtle">
              {cart.items.map((item) => (
                <li key={`${item.dish_id}-${item.id}`} className="flex items-start justify-between gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium text-ink">{item.dish_name}</div>
                    <div className="mt-0.5 text-xs text-ink-muted">
                      {item.quantity} × {formatINR(item.current_price || item.price_at_addition)}
                    </div>
                  </div>
                  <div className="shrink-0 text-sm font-semibold text-ink">
                    {formatINR(item.line_total || item.quantity * item.price_at_addition)}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="border-t border-border-subtle bg-[#FAF8F5] px-5 py-4">
        <div className="mb-3 flex items-center justify-between text-sm">
          <span className="text-ink-muted">Total payable</span>
          <span className="text-base font-bold text-ink">{formatINR(cart.total_amount)}</span>
        </div>
        <button
          type="button"
          disabled={isEmpty || disabled}
          onClick={onPreviewCheckout}
          className="w-full rounded-xl bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Preview Order
        </button>
        <p className="mt-2 text-center text-[11px] text-ink-muted">
          To modify items, just ask Genie in chat.
        </p>
      </div>
    </div>
  );
}
