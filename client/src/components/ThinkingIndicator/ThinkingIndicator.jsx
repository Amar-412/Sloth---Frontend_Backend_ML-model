import './ThinkingIndicator.css';

export default function ThinkingIndicator({ message }) {
  return (
    <div className="message message--assistant message--thinking" aria-live="polite" aria-busy="true">
      <span className="message-avatar thinking-avatar" aria-hidden="true">🦥</span>
      <div className="message-bubble thinking-bubble">
        <p className="thinking-text">{message}</p>
        <span className="thinking-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </span>
      </div>
    </div>
  );
}
