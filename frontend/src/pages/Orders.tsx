import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2, Menu, MessageSquare, Package, Radio, RefreshCw, Search } from 'lucide-react';
import { toast } from 'sonner';
import { extractApiError } from '../api/axios';
import { fetchOrders, streamOrderStatus } from '../api/orders';
import { AppLayout } from '../components/layout/AppLayout';
import { OrderTimeline } from '../components/orders/OrderTimeline';
import { useAppState } from '../contexts/AppStateContext';
import { useAuth } from '../contexts/AuthContext';
import type { OrderStatusEvent, OrderSummary } from '../types/order';
import { formatINR, formatRelativeTime } from '../utils/format';

export default function Orders() {
  const { recentOrders, updateOrderStatus } = useAppState();
  const { clearUser } = useAuth();
  const navigate = useNavigate();

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [orders, setOrders] = useState<OrderSummary[]>(recentOrders);
  const [loadingOrders, setLoadingOrders] = useState(true);
  const [ordersError, setOrdersError] = useState<string | null>(null);

  const [orderIdInput, setOrderIdInput] = useState('');
  const [activeOrderId, setActiveOrderId] = useState<string | null>(
    recentOrders[0]?.id ?? null
  );
  const [liveStatus, setLiveStatus] = useState<OrderStatusEvent | null>(null);
  const [trackingError, setTrackingError] = useState<string | null>(null);
  const [isTracking, setIsTracking] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const loadOrders = useCallback(async () => {
    setLoadingOrders(true);
    setOrdersError(null);
    try {
      const data = await fetchOrders(25);
      setOrders(data);
    } catch (err) {
      setOrdersError(extractApiError(err, 'Failed to load order history.'));
    } finally {
      setLoadingOrders(false);
    }
  }, []);

  const startTracking = useCallback(
    (orderId: string) => {
      const cleaned = orderId.trim();
      if (!cleaned) return;
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setActiveOrderId(cleaned);
      setLiveStatus(null);
      setTrackingError(null);
      setIsTracking(true);

      streamOrderStatus({
        orderId: cleaned,
        signal: controller.signal,
        onUnauthorized: () => {
          clearUser();
          navigate('/login');
        },
        onStatus: (ev) => {
          setLiveStatus(ev);
          updateOrderStatus(ev.order_id, ev.status);
          setOrders((prev) =>
            prev.map((o) => (o.id === ev.order_id ? { ...o, status: ev.status } : o))
          );
          if (ev.status === 'DELIVERED' || ev.status === 'CANCELLED') {
            setIsTracking(false);
          }
        },
        onError: (msg) => {
          setTrackingError(msg);
          setIsTracking(false);
          toast.error(msg);
        },
      })
        .catch((err) => {
          if (controller.signal.aborted) return;
          setTrackingError(err instanceof Error ? err.message : 'Tracking connection failed.');
          setIsTracking(false);
        })
        .finally(() => {
          if (!controller.signal.aborted) setIsTracking(false);
        });
    },
    [clearUser, navigate, updateOrderStatus]
  );

  useEffect(() => {
    void loadOrders();
    if (activeOrderId) {
      startTracking(activeOrderId);
    }
    return () => {
      abortRef.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleTrackSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    startTracking(orderIdInput);
  };

  return (
    <AppLayout sidebarOpen={sidebarOpen} onCloseSidebar={() => setSidebarOpen(false)}>
      <header className="flex items-center justify-between border-b border-border-subtle bg-white px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open menu"
            className="rounded-lg p-1.5 text-ink-muted hover:bg-[#F5F1EC] lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div>
            <h1 className="text-base font-bold text-ink">Orders & Live Tracking</h1>
            <p className="text-xs text-ink-muted">Order history & real-time SSE tracking</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadOrders()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border-subtle bg-white px-3 py-1.5 text-xs font-semibold text-ink hover:bg-[#F5F1EC]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingOrders ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => navigate('/')}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border-subtle bg-white px-3 py-1.5 text-xs font-semibold text-ink hover:bg-[#F5F1EC]"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            Chat
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-4 sm:p-6">
        <div className="mx-auto max-w-4xl space-y-6">
          {/* Manual Order ID Tracker */}
          <form
            onSubmit={handleTrackSubmit}
            className="flex flex-col gap-3 rounded-2xl border border-border-subtle bg-white p-5 sm:flex-row sm:items-end"
          >
            <div className="flex-1">
              <label htmlFor="order-id" className="mb-1.5 block text-sm font-medium text-ink">
                Track an order by ID
              </label>
              <div className="relative">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
                <input
                  id="order-id"
                  type="text"
                  value={orderIdInput}
                  onChange={(e) => setOrderIdInput(e.target.value)}
                  placeholder="e.g. ORD_XXXXXXXXXXXX"
                  className="w-full rounded-xl border border-border-subtle py-2.5 pl-9 pr-3.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                />
              </div>
            </div>
            <button
              type="submit"
              className="rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-600"
            >
              Track Live
            </button>
          </form>

          {/* Active Live Tracking Card */}
          {activeOrderId && (
            <div className="rounded-2xl border border-border-subtle bg-white p-6">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Tracking Order
                  </div>
                  <div className="text-lg font-bold text-ink">{activeOrderId}</div>
                </div>
                {isTracking && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
                    <Radio className="h-3.5 w-3.5 animate-pulse" />
                    Live
                  </span>
                )}
              </div>

              {trackingError ? (
                <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                  {trackingError}
                </div>
              ) : liveStatus ? (
                <OrderTimeline
                  status={liveStatus.status}
                  etaMinutes={liveStatus.estimated_delivery_minutes}
                />
              ) : (
                <div className="text-sm text-ink-muted">Connecting to live status stream...</div>
              )}
            </div>
          )}

          {/* Previous Orders List */}
          <div className="rounded-2xl border border-border-subtle bg-white p-6">
            <h2 className="mb-4 text-sm font-semibold text-ink">Your Orders</h2>

            {loadingOrders ? (
              <div className="flex items-center justify-center gap-2 py-10 text-sm text-ink-muted">
                <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
                Loading your orders...
              </div>
            ) : ordersError ? (
              <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                {ordersError}
              </div>
            ) : orders.length === 0 ? (
              <div className="flex flex-col items-center py-8 text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F6F3EE] text-ink-muted">
                  <Package className="h-6 w-6" />
                </div>
                <p className="text-sm font-medium text-ink">No orders yet</p>
                <p className="mt-1 max-w-sm text-xs leading-relaxed text-ink-muted">
                  Ask Twiggy Genie to find a restaurant and place your first order.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-border-subtle">
                {orders.map((order) => {
                  const itemsSummary = (order.items || [])
                    .map((i) => `${i.quantity}× ${i.dish_name_snapshot || i.dish_name || i.dish_id}`)
                    .join(', ');
                  return (
                    <li
                      key={order.id}
                      className="flex flex-wrap items-center justify-between gap-3 py-4"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-ink">
                            {order.restaurant_name || order.restaurant_id || order.id}
                          </span>
                          <span className="rounded-full bg-[#F5F1EC] px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                            {order.status}
                          </span>
                        </div>
                        {itemsSummary && (
                          <p className="mt-0.5 truncate text-xs text-ink-muted">{itemsSummary}</p>
                        )}
                        <div className="mt-1 text-xs text-ink-muted">
                          {order.id} · {formatINR(order.total_amount)}
                          {order.created_at ? ` · ${formatRelativeTime(order.created_at)}` : ''}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => startTracking(order.id)}
                        className="shrink-0 rounded-xl border border-border-subtle px-3.5 py-1.5 text-xs font-semibold text-ink transition hover:bg-[#F5F1EC]"
                      >
                        Track Order
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      </div>
    </AppLayout>
  );
}
