import React, { createContext, useCallback, useContext, useState } from 'react';
import { deleteConversation, listConversations } from '../api/conversations';
import { fetchCart } from '../api/orders';
import type { Conversation } from '../types/conversation';
import type { CartState, OrderPreview, OrderSummary } from '../types/order';

const EMPTY_CART: CartState = {
  restaurant_id: null,
  restaurant_name: null,
  items: [],
  total_items: 0,
  total_amount: 0,
};

interface AppStateContextValue {
  cart: CartState;
  latestPreview: OrderPreview | null;
  recentOrders: OrderSummary[];
  conversations: Conversation[];
  updateCartFromTool: (payload: Record<string, unknown>) => void;
  refreshCart: () => Promise<void>;
  clearCartState: () => void;
  setLatestPreview: (preview: OrderPreview | null) => void;
  recordOrder: (order: OrderSummary) => void;
  updateOrderStatus: (orderId: string, status: string) => void;
  loadConversations: () => Promise<Conversation[]>;
  upsertConversation: (conv: Conversation) => void;
  removeConversation: (threadId: string) => Promise<void>;
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

export function AppStateProvider({ children }: { children: React.ReactNode }) {
  const [cart, setCart] = useState<CartState>(EMPTY_CART);
  const [latestPreview, setLatestPreview] = useState<OrderPreview | null>(null);
  const [recentOrders, setRecentOrders] = useState<OrderSummary[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);

  const updateCartFromTool = useCallback((payload: Record<string, unknown>) => {
    const items = Array.isArray(payload.items) ? (payload.items as CartState['items']) : [];
    setCart({
      id: typeof payload.id === 'string' ? payload.id : undefined,
      restaurant_id: typeof payload.restaurant_id === 'string' ? payload.restaurant_id : null,
      restaurant_name: typeof payload.restaurant_name === 'string' ? payload.restaurant_name : null,
      items,
      total_items:
        typeof payload.total_items === 'number'
          ? payload.total_items
          : items.reduce((s, i) => s + (i.quantity || 0), 0),
      total_amount: typeof payload.total_amount === 'number' ? payload.total_amount : 0,
    });
  }, []);

  const refreshCart = useCallback(async () => {
    try {
      const data = await fetchCart();
      updateCartFromTool(data as unknown as Record<string, unknown>);
    } catch {
      // Leave current cart untouched if MCP is momentarily unreachable
    }
  }, [updateCartFromTool]);

  const clearCartState = useCallback(() => {
    setCart(EMPTY_CART);
  }, []);

  const recordOrder = useCallback((order: OrderSummary) => {
    setRecentOrders((prev) => [order, ...prev.filter((o) => o.id !== order.id)]);
  }, []);

  const updateOrderStatus = useCallback((orderId: string, status: string) => {
    setRecentOrders((prev) =>
      prev.map((o) => (o.id === orderId ? { ...o, status } : o))
    );
  }, []);

  const loadConversations = useCallback(async () => {
    try {
      const list = await listConversations();
      setConversations(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const upsertConversation = useCallback((conv: Conversation) => {
    setConversations((prev) => [conv, ...prev.filter((c) => c.thread_id !== conv.thread_id)]);
  }, []);

  const removeConversation = useCallback(async (threadId: string) => {
    await deleteConversation(threadId);
    setConversations((prev) => prev.filter((c) => c.thread_id !== threadId));
  }, []);

  return (
    <AppStateContext.Provider
      value={{
        cart,
        latestPreview,
        recentOrders,
        conversations,
        updateCartFromTool,
        refreshCart,
        clearCartState,
        setLatestPreview,
        recordOrder,
        updateOrderStatus,
        loadConversations,
        upsertConversation,
        removeConversation,
      }}
    >
      {children}
    </AppStateContext.Provider>
  );
}

export function useAppState(): AppStateContextValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) throw new Error('useAppState must be used inside AppStateProvider');
  return ctx;
}
