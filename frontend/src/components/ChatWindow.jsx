import { useState } from "react";

import { COPY } from "../copy.js";
import { useChat } from "../hooks/useChat.js";
import ChatDrawer from "./ChatDrawer.jsx";
import Composer from "./Composer.jsx";
import Header from "./Header.jsx";
import Hero from "./Hero.jsx";
import MessageList from "./MessageList.jsx";
import Snow from "./Snow.jsx";
import Valley from "./Valley.jsx";

export default function ChatWindow() {
  const {
    sessionId,
    chats,
    messages,
    isLoading,
    isReplying,
    error,
    send,
    openChat,
    newChat,
    removeChat,
  } = useChat();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const welcome = !isLoading && messages.length === 0;

  return (
    <main className={`page ${welcome ? "welcome" : "chat"}`}>
      <Header
        // The chat stays in the list. On the welcome screen there is nothing to do.
        onHome={() => !welcome && newChat()}
        onOpenChats={() => setDrawerOpen(true)}
        showNewChat={!welcome}
        onNewChat={newChat}
        disabled={isReplying}
      />
      {welcome && <Hero />}
      {isLoading && <div className="messages">{COPY.loading}</div>}
      {!isLoading && !welcome && (
        <MessageList messages={messages} isReplying={isReplying} />
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {/* A new key per chat, so typed text does not follow into another one. */}
      <Composer
        key={sessionId}
        onSend={send}
        disabled={isLoading || isReplying}
        welcome={welcome}
      />
      <Valley />
      <Snow />
      <ChatDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        chats={chats}
        activeId={sessionId}
        onOpen={openChat}
        onNew={newChat}
        onRemove={removeChat}
        disabled={isReplying}
      />
    </main>
  );
}
