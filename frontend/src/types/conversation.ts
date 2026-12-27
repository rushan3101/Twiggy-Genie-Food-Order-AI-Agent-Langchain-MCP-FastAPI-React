export interface Conversation {
  thread_id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface ConversationDetail extends Conversation {
  messages: ConversationMessage[];
  pending_approval: PendingApproval | null;
}

export interface PendingApproval {
  thread_id?: string;
  tool?: string;
  action_requests?: Array<{
    name?: string;
    args?: Record<string, unknown>;
    description?: string;
  }>;
  review_configs?: Array<{
    action_name?: string;
    allowed_decisions?: string[];
  }>;
  message?: string;
}
