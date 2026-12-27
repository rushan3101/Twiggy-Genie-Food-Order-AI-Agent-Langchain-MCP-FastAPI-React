import axios, { AxiosError } from 'axios';

export const GENIE_API_URL = (
  import.meta.env.VITE_GENIE_API_URL || 'http://localhost:8002'
).replace(/\/+$/, '');

export const apiClient = axios.create({
  baseURL: GENIE_API_URL,
  withCredentials: true,
  timeout: 20000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

export function extractApiError(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<{ detail?: string; error?: string; message?: string }>;
    if (axiosErr.code === 'ECONNABORTED') {
      return 'Request timed out waiting for the Genie backend. Please retry.';
    }
    if (!axiosErr.response) {
      return 'Unable to reach the Genie backend. Make sure genie-mcp-client is running on the configured URL (and restart it if you recently updated backend code).';
    }
    const data = axiosErr.response.data;
    if (data && typeof data === 'object') {
      if (typeof data.detail === 'string') return data.detail;
      if (typeof data.error === 'string') return data.error;
      if (typeof data.message === 'string') return data.message;
    }
    return `Request failed with status ${axiosErr.response.status}.`;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}
