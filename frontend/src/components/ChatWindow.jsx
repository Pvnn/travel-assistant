import { useChat } from "../hooks/useChat.js";
import Composer from "./Composer.jsx";
import MessageList from "./MessageList.jsx";
import Snow from "./Snow.jsx";
import Valley from "./Valley.jsx";

export default function ChatWindow() {
  const { messages, isLoading, isReplying, error, send, newChat } = useChat();
  const welcome = !isLoading && messages.length === 0;

  return (
    <main className={`page ${welcome ? "welcome" : "chat"}`}>
      <header>
        <span className="wordmark">pahadi stays</span>
        {!welcome && (
          <button className="pill" onClick={newChat} disabled={isReplying}>
            New chat
          </button>
        )}
      </header>
      {welcome && (
        <div className="hero">
          <h1>Where in the hills next?</h1>
          <p>
            Tell me where in Himachal, your dates and how many people. I’ll help
            you find a stay.
          </p>
        </div>
      )}
      {isLoading && <div className="messages">Loading…</div>}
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
