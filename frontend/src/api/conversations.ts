import { apiClient } from './axios';
import type { Conversation, ConversationDetail } from '../types/conversation';

export async function listConversations(): Promise<Conversation[]> {
  const { data } = await apiClient.get<Conversation[]>('/api/conversations');
  return data;
}

export async function createConversation(title?: string): Promise<Conversation> {
  const { data } = await apiClient.post<Conversation>('/api/conversations', {
    title: title || 'New conversation',
  });
  return data;
}

export async function getConversation(threadId: string): Promise<ConversationDetail> {
  const { data } = await apiClient.get<ConversationDetail>(`/api/conversations/${encodeURIComponent(threadId)}`);
  return data;
}

export async function deleteConversation(threadId: string): Promise<void> {
  await apiClient.delete(`/api/conversations/${encodeURIComponent(threadId)}`);
}
