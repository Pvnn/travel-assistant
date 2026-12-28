import { COPY } from "../copy.js";

export default function Header({
  onOpenChats,
  onHome,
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
        <a
          className="wordmark"
          href="/"
          onClick={(event) => {
            // Ctrl or Cmd click still opens a new tab.
            if (event.ctrlKey || event.metaKey || event.shiftKey) return;
            event.preventDefault();
            onHome();
          }}
        >
          {COPY.wordmark}
        </a>
      </div>
      {showNewChat && (
        <button className="pill new-chat" onClick={onNewChat} disabled={disabled}>
          {COPY.newChat}
        </button>
      )}
    </header>
  );
}
