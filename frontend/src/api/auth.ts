import { apiClient } from './axios';
import type {
  AuthSessionResponse,
  DietType,
  LoginPayload,
  RegisterPayload,
  UserProfile,
} from '../types/auth';

export interface UpdateProfilePayload {
  name?: string;
  address?: string;
  city?: string;
  diet?: DietType;
  allergens?: string[];
  default_budget?: number;
}

export async function registerUser(payload: RegisterPayload): Promise<AuthSessionResponse> {
  const { data } = await apiClient.post<AuthSessionResponse>('/api/auth/register', payload);
  return data;
}

export async function loginUser(payload: LoginPayload): Promise<AuthSessionResponse> {
  const { data } = await apiClient.post<AuthSessionResponse>('/api/auth/login', payload);
  return data;
}

export async function logoutUser(): Promise<void> {
  await apiClient.post('/api/auth/logout');
}

export async function fetchMe(): Promise<UserProfile> {
  const { data } = await apiClient.get<UserProfile>('/api/auth/me');
  return data;
}

export async function updateProfile(payload: UpdateProfilePayload): Promise<UserProfile> {
  const { data } = await apiClient.put<UserProfile>('/api/auth/me', payload);
  return data;
}
