export type DietType = 'veg' | 'jain' | 'eggetarian' | 'nonveg';

export interface UserProfile {
  user_id: string;
  email: string;
  name: string | null;
  address: string | null;
  city: string | null;
  diet: DietType | string | null;
  allergens: string[];
  default_budget: number | null;
}

export interface RegisterPayload {
  email: string;
  password: string;
  name?: string;
  address?: string;
  city: string;
  diet: DietType;
  allergens: string[];
  default_budget?: number;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface AuthSessionResponse {
  user_id: string;
  email: string;
  session_token: string;
  message: string;
}
