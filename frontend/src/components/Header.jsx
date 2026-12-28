import { COPY } from "../copy.js";

export default function Header({ showNewChat, onNewChat, disabled }) {
  return (
    <header>
      <span className="wordmark">{COPY.wordmark}</span>
      {showNewChat && (
        <button className="pill" onClick={onNewChat} disabled={disabled}>
          {COPY.newChat}
        </button>
      )}
    </header>
  );
}
