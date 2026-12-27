export type ToolExecutionStatus = 'running' | 'success' | 'error';

export interface ToolExecutionStep {
  id: string;
  tool: string;
  label: string;
  status: ToolExecutionStatus;
  error?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  tools?: ToolExecutionStep[];
  isStreaming?: boolean;
  isError?: boolean;
}

export interface SSEEvent {
  event: string;
  data: Record<string, unknown>;
}
