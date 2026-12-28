import { COPY } from "../copy.js";
import { useChat } from "../hooks/useChat.js";
import Composer from "./Composer.jsx";
import Header from "./Header.jsx";
import Hero from "./Hero.jsx";
import MessageList from "./MessageList.jsx";
import Snow from "./Snow.jsx";
import Valley from "./Valley.jsx";

export default function ChatWindow() {
  const { messages, isLoading, isReplying, error, send, newChat } = useChat();
  const welcome = !isLoading && messages.length === 0;

  return (
    <main className={`page ${welcome ? "welcome" : "chat"}`}>
      <Header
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
      <Composer
        onSend={send}
        disabled={isLoading || isReplying}
        welcome={welcome}
      />
      <Valley />
      <Snow />
    </main>
  );
}
