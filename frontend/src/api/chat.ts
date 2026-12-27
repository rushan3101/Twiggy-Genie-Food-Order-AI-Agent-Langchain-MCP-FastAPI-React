import { GENIE_API_URL } from './axios';
import type { SSEEvent } from '../types/chat';

function parseSSEBlock(block: string): SSEEvent | null {
  let eventName = 'message';
  const dataLines: string[] = [];

  for (const rawLine of block.split('\n')) {
    const line = rawLine.trimEnd();
    if (!line || line.startsWith(':')) continue;
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trim());
    }
  }

  if (dataLines.length === 0) return null;
  const joined = dataLines.join('\n');
  try {
    const parsed = JSON.parse(joined);
    return {
      event: eventName,
      data: parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>) : { value: parsed },
    };
  } catch {
    return { event: eventName, data: { content: joined } };
  }
}

export async function consumeSSEStream(
  path: string,
  options: {
    method: 'GET' | 'POST';
    body?: Record<string, unknown>;
    signal?: AbortSignal;
    onEvent: (event: SSEEvent) => void;
    onUnauthorized?: () => void;
  }
): Promise<void> {
  const headers: Record<string, string> = {
    Accept: 'text/event-stream',
  };
  if (options.body) {
    headers['Content-Type'] = 'application/json';
  }

  const response = await fetch(`${GENIE_API_URL}${path}`, {
    method: options.method,
    headers,
    credentials: 'include',
    body: options.body ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (response.status === 401) {
    options.onUnauthorized?.();
    throw new Error('Your session has expired. Please log in again.');
  }

  if (!response.ok || !response.body) {
    let detail = `Request failed (${response.status})`;
    try {
      const json = await response.json();
      if (typeof json?.detail === 'string') detail = json.detail;
      else if (typeof json?.error === 'string') detail = json.error;
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');

      let separatorIdx = buffer.indexOf('\n\n');
      while (separatorIdx !== -1) {
        const block = buffer.slice(0, separatorIdx);
        buffer = buffer.slice(separatorIdx + 2);
        const parsed = parseSSEBlock(block);
        if (parsed) {
          options.onEvent(parsed);
        }
        separatorIdx = buffer.indexOf('\n\n');
      }
    }

    if (buffer.trim()) {
      const parsed = parseSSEBlock(buffer);
      if (parsed) options.onEvent(parsed);
    }
  } finally {
    reader.releaseLock();
  }
}

export async function streamChatMessage(params: {
  threadId: string;
  message: string;
  signal?: AbortSignal;
  onEvent: (event: SSEEvent) => void;
  onUnauthorized?: () => void;
}): Promise<void> {
  return consumeSSEStream('/api/chat', {
    method: 'POST',
    body: { thread_id: params.threadId, message: params.message },
    signal: params.signal,
    onEvent: params.onEvent,
    onUnauthorized: params.onUnauthorized,
  });
}

export async function streamChatResume(params: {
  threadId: string;
  decision: 'approve' | 'reject';
  reason?: string;
  signal?: AbortSignal;
  onEvent: (event: SSEEvent) => void;
  onUnauthorized?: () => void;
}): Promise<void> {
  return consumeSSEStream('/api/chat/resume', {
    method: 'POST',
    body: {
      thread_id: params.threadId,
      decision: params.decision,
      ...(params.reason ? { reason: params.reason } : {}),
    },
    signal: params.signal,
    onEvent: params.onEvent,
    onUnauthorized: params.onUnauthorized,
  });
}
