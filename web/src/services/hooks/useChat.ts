import axios from 'axios';
import { useState } from 'react';
import { sendMessage as sendApiMessage, type ChatHistoryTurn } from '../chatApi';

export interface ChatMessageData {
  role: 'user' | 'bot';
  text: string;
  failed?: boolean;
}

// Stateless backend: the client owns conversation memory. Keep the last
// 8 messages (4 user + 4 bot) — enough context for a 2–5 sentence assistant
// without growing payloads.
const HISTORY_WINDOW = 8;

// crypto.randomUUID() only exists in a secure context. The portal is also served
// over plain http:// (e.g. the IT414 VM at http://192.168.x.x), where it is
// undefined and calling it throws. crypto.getRandomValues() *is* available
// there, so build an RFC 4122 v4 UUID by hand — the backend validates
// conversation_id as a real UUID, so a timestamp/id string would be a 422.
function newConversationId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // version 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // variant 10xx
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function toHistoryTurns(messages: ChatMessageData[]): ChatHistoryTurn[] {
  return messages
    // The greeting is not part of the real conversation.
    .filter((m, i) => !m.failed && !(m.role === 'user' && messages[i + 1]?.failed))
    .slice(-HISTORY_WINDOW)
    .map((m) => ({
      role: (m.role === 'bot' ? 'model' : 'user') as ChatHistoryTurn['role'],
      text: m.text,
    }));
}

export interface UseChatReturn {
  messages: ChatMessageData[];
  isLoading: boolean;
  sendMessage: (text: string) => Promise<void>;
  retryLastMessage: () => void;
}

export function useChat(): UseChatReturn {
  const [messages, setMessages] = useState<ChatMessageData[]>([
    {
      role: 'bot',
      text: 'Hello! I am your TrashVision assistant. How can I help you today?',
    },
  ]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  
  const [conversationId] = useState<string>(() => newConversationId());

  const send = async (text: string, retry = false): Promise<void> => {
    const trimmedText = text.trim();
    if (!trimmedText || isLoading) return;

    const userMsg: ChatMessageData = { role: 'user', text: trimmedText };
    const previousMessages = retry ? messages.slice(0, -2) : messages;
    setMessages([...previousMessages, userMsg]);
    setIsLoading(true);

    try {
      // Snapshot history BEFORE appending the new user message, and strip
      // the initial greeting from it.
      const history = toHistoryTurns(previousMessages.slice(1));
      const data = await sendApiMessage(conversationId, trimmedText, history);
      setMessages((prev) => [...prev, { role: 'bot', text: data.reply }]);
    } catch (error) {
      console.error('Chat error:', error);
      // Pick an error-specific message instead of a blanket "connection
      // issue". A 401 means a token WAS sent and rejected — an expired
      // session (anonymous requests send no token). A 429 is the server-side
      // limiter protecting the Gemini credit budget. Anything else (network,
      // CORS, server down) gets the fallback text below.
      let fallbackText =
        'Sorry, I ran into an issue connecting to the service. Please try again.';
      if (axios.isAxiosError(error) && error.response?.status === 401) {
        fallbackText =
          'Your session has expired. Sign in again to keep using the assistant.';
      } else if (axios.isAxiosError(error) && error.response?.status === 429) {
        fallbackText =
          'You are sending messages too quickly. Please wait a moment and try again.';
      }
      setMessages((prev) => [
        ...prev,
        {
          role: 'bot',
          text: fallbackText,
          failed: true,
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  return {
    messages,
    isLoading,
    sendMessage: (text) => send(text),
    retryLastMessage: () => {
      const lastUserMessage = messages.at(-2);
      if (messages.at(-1)?.failed && lastUserMessage?.role === 'user') void send(lastUserMessage.text, true);
    },
  };
}