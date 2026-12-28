import { COPY } from "../copy.js";

export default function Header({
  onOpenChats,
  showNewChat,
  onNewChat,
  disabled,
}) {
  return (
    <header>
      <div className="brand">
        <button
          className="icon-button"
          onClick={onOpenChats}
          aria-label={COPY.chats}
        >
          <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
            <path
              d="M4 7h16M4 12h16M4 17h16"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
        <span className="wordmark">{COPY.wordmark}</span>
      </div>
      {showNewChat && (
        <button className="pill new-chat" onClick={onNewChat} disabled={disabled}>
          {COPY.newChat}
        </button>
      )}
    </header>
  );
}
