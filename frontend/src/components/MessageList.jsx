import { useEffect, useRef } from "react";

import Markdown from "./Markdown.jsx";
import ToolSteps from "./ToolSteps.jsx";

export default function MessageList({ messages, isReplying }) {
  const end = useRef(null);
  useEffect(() => {
    end.current.scrollIntoView({ block: "nearest" });
  }, [messages]);

  return (
    <div className="messages" aria-live="polite">
      {messages.map((message, index) => {
        const waiting = isReplying && index === messages.length - 1;
        return (
          <div key={index} className={`message ${message.role}`}>
            <ToolSteps steps={message.steps} />
            {(message.text || waiting) && (
              <div className="bubble">
                {message.role === "assistant" && message.text ? (
                  <Markdown text={message.text} />
                ) : (
                  message.text || "…"
                )}
              </div>
            )}
          </div>
        );
      })}
      <div ref={end} />
    </div>
  );
}
