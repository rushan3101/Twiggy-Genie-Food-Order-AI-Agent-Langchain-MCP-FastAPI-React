export interface CartItem {
  id: number;
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  quantity: number;
  price_at_addition: number;
  current_price: number;
  line_total: number;
  veg_type?: string;
  jain_friendly?: boolean;
  allergens?: string[];
}

export interface CartState {
  id?: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  total_items: number;
  total_amount: number;
}

export interface OrderPreviewItem {
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface OrderPreview {
  confirmation_id: string;
  restaurant_id: string;
  restaurant_name: string;
  total: number;
  items: OrderPreviewItem[];
  eta_minutes: number;
  eta_is_estimated?: boolean;
  eta_note?: string;
  expires_in_seconds: number;
  requires_extra_approval: boolean;
  high_value_threshold?: number;
  approval_reason?: string | null;
}

export interface OrderSummary {
  id: string;
  restaurant_id?: string;
  restaurant_name?: string;
  status: string;
  total_amount: number;
  delivery_address?: string;
  estimated_delivery_minutes?: number;
  created_at?: string;
  items?: Array<{
    dish_id: string;
    dish_name_snapshot?: string;
    dish_name?: string;
    quantity: number;
    unit_price: number;
  }>;
}

export interface OrderStatusEvent {
  order_id: string;
  status: 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED' | string;
  estimated_delivery_minutes?: number | null;
  updated_at?: string | null;
  can_cancel?: boolean;
}
