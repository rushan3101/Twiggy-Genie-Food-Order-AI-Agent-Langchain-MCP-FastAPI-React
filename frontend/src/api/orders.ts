import { apiClient } from './axios';
import { consumeSSEStream } from './chat';
import type { CartState, OrderStatusEvent, OrderSummary } from '../types/order';

export async function fetchOrders(limit = 25): Promise<OrderSummary[]> {
  const { data } = await apiClient.get<OrderSummary[]>('/api/orders', {
    params: { limit },
    timeout: 35000,
  });
  return Array.isArray(data) ? data : [];
}

export async function fetchCart(): Promise<CartState> {
  const { data } = await apiClient.get<CartState>('/api/cart', {
    timeout: 30000,
  });
  return data;
}

export async function streamOrderStatus(params: {
  orderId: string;
  signal?: AbortSignal;
  onStatus: (status: OrderStatusEvent) => void;
  onError: (message: string) => void;
  onUnauthorized?: () => void;
}): Promise<void> {
  return consumeSSEStream(`/api/orders/${encodeURIComponent(params.orderId)}/stream`, {
    method: 'GET',
    signal: params.signal,
    onUnauthorized: params.onUnauthorized,
    onEvent: (ev) => {
      if (ev.event === 'order_status') {
        params.onStatus(ev.data as unknown as OrderStatusEvent);
      } else if (ev.event === 'error') {
        params.onError(String(ev.data.error || 'Unable to track order.'));
      }
    },
  });
}
