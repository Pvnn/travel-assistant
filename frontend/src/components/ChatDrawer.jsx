import { useEffect, useRef } from "react";

import { COPY } from "../copy.js";

const day = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
});

// Past chats in a panel from the left. A modal <dialog> gives us the focus trap,
// Esc to close and the backdrop.
export default function ChatDrawer({
  open,
  onClose,
  chats,
  activeId,
  onOpen,
  onNew,
  onRemove,
  disabled,
}) {
  const dialog = useRef(null);

  useEffect(() => {
    if (open && !dialog.current.open) dialog.current.showModal();
    if (!open && dialog.current.open) dialog.current.close();
  }, [open]);

  // Close first, so the new chat's text box can take the focus.
  function pick(action) {
    dialog.current.close();
    action();
  }

  return (
    <dialog
      ref={dialog}
      className="drawer"
      aria-label={COPY.chats}
      onClose={onClose}
      // The panel fills the dialog, so only a backdrop click hits the dialog.
      onClick={(event) => {
        if (event.target === dialog.current) dialog.current.close();
      }}
    >
      <div className="drawer-panel">
        <div className="drawer-top">
          <h2>{COPY.chats}</h2>
          <button
            className="icon-button"
            onClick={() => dialog.current.close()}
            aria-label={COPY.closeChats}
          >
            ×
          </button>
        </div>
        <button className="pill" onClick={() => pick(onNew)} disabled={disabled}>
          {COPY.newChat}
        </button>
        {!chats.length && <p className="drawer-note">{COPY.noChats}</p>}
        <ul className="chat-list">
          {chats.map((chat) => (
            <li key={chat.id}>
              <button
                className="chat-open"
                onClick={() => pick(() => onOpen(chat.id))}
                disabled={disabled}
                aria-current={chat.id === activeId || undefined}
              >
                <span className="chat-title">{chat.title}</span>
                <span className="chat-date">{day.format(chat.updatedAt)}</span>
              </button>
              <button
                className="icon-button"
                onClick={() => {
                  if (!window.confirm(COPY.confirmRemove)) return;
                  // Removing the open chat starts a new one, so close too.
                  if (chat.id === activeId) pick(() => onRemove(chat.id));
                  else onRemove(chat.id);
                }}
                disabled={disabled}
                aria-label={`${COPY.removeChat}: ${chat.title}`}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <p className="drawer-note">{COPY.deviceOnly}</p>
      </div>
    </dialog>
  );
}
