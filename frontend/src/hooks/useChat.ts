import { useRef, useState } from 'react';
import { api, ApiError } from '../api/client';
import type { ChatMessage } from '../components/ChatPanel';
import type { ChatProvider, ChatResponse, MapLocation } from '../types';
export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [lastResponse, setLastResponse] = useState<ChatResponse | null>(null);
  const [lastQuestion, setLastQuestion] = useState('');
  const [error, setError] = useState<string | null>(null);
  const contextVersion = useRef(0);
  const conversationId = useRef<string>();
  const clearResult = () => { contextVersion.current++; setLastResponse(null); setLastQuestion(''); setError(null); };
  const resetConversation = () => {
    clearResult();
    conversationId.current = undefined;
    setMessages([]);
  };
  const sendMessage = async (message: string, location?: MapLocation | null, selectedIntersectionId?: number, provider: ChatProvider = 'legacy', accessToken?: string) => {
    if (loading) return;
    const version = contextVersion.current;
    setMessages(prev => [...prev, { role: 'user', content: message, timestamp: new Date() }]);
    setLoading(true); setLastResponse(null); setLastQuestion(message); setError(null);
    try {
      const useSnapshot = provider === 'snowflake_snapshot';
      const res = await api.chat({
        message, provider,
        location: useSnapshot ? undefined : location || undefined,
        selected_intersection_id: useSnapshot ? undefined : selectedIntersectionId,
        conversation_id: conversationId.current,
      }, useSnapshot ? accessToken?.trim() : undefined);
      conversationId.current = res.conversation_id;
      if (version === contextVersion.current) {
        setLastResponse(res);
        setMessages(prev => [...prev, { role: 'agent', content: res.message, timestamp: new Date() }]);
      } else {
        setMessages(prev => [...prev, { role: 'agent', content: 'The location changed while this request was running. Ask again to analyze your new selection.', timestamp: new Date() }]);
      }
    } catch (err) {
      let msg = 'The analysis service could not be reached. Please try again.';
      if (err instanceof ApiError && provider === 'snowflake_snapshot') {
        if (err.status === 401 || err.status === 403) msg = 'A valid analyst access token is required for Snowflake snapshot mode.';
        if (err.status === 429) msg = 'Snapshot request budget or concurrency limit reached. Try later.';
      }
      if (version === contextVersion.current) setError(msg);
      setMessages(prev => [...prev, { role: 'agent', content: msg, timestamp: new Date() }]);
    } finally { setLoading(false); }
  };
  return { messages, sendMessage, loading, lastResponse, lastQuestion, error, clearResult, resetConversation };
}
