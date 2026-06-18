import { useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import ThinkingIndicator from '../ThinkingIndicator/ThinkingIndicator';
import './MessageList.css';

export default function MessageList({ messages, isThinking, thinkingMessage }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isThinking, thinkingMessage]);

  const hasContent = messages?.length > 0 || isThinking;

  if (!hasContent) return null;

  return (
    <div className="message-list">
      {messages.map((msg) => (
        <div key={msg.id} className={`message message--${msg.role}`}>
          {msg.role === 'assistant' && (
            <span className="message-avatar" aria-hidden="true">🦥</span>
          )}
          <div className="message-bubble">
            <div className="message-markdown">
              <ReactMarkdown>{msg.content}</ReactMarkdown>
            </div>
          </div>
        </div>
      ))}
      {isThinking && <ThinkingIndicator message={thinkingMessage} />}
      <div ref={bottomRef} />
    </div>
  );
}
