// The chat's state: messages, whether a reply is on its way, and errors.
import { useEffect, useState } from "react";

import { fetchHistory, streamMessage } from "../api/streamClient.js";

const KEY = "travel-session-id";

// sessionStorage survives a refresh and is cleared when the tab closes.
function loadSessionId() {
  let id = sessionStorage.getItem(KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(KEY, id);
  }
  return id;
}

/** How one stream event changes the reply being written. */
function applyEvent(reply, name, data) {
  switch (name) {
    case "RunContent":
      return { ...reply, text: reply.text + (data.content ?? "") };
    case "ToolCallStarted": {
      const step = {
        id: data.tool.tool_call_id,
        name: data.tool.tool_name,
        done: false,
      };
      return { ...reply, steps: [...reply.steps, step] };
    }
    case "ToolCallCompleted":
      return {
        ...reply,
        steps: reply.steps.map((step) =>
          step.id === data.tool.tool_call_id ? { ...step, done: true } : step,
        ),
      };
    default:
      return reply;
  }
}

export function useChat() {
  const [sessionId] = useState(loadSessionId);
  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isReplying, setIsReplying] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchHistory(sessionId)
      .then(setMessages)
      .catch(() => setError("Could not load the chat. Is the server running?"))
      .finally(() => setIsLoading(false));
  }, [sessionId]);

  // The reply being written is always the last message.
  function updateReply(change) {
    setMessages((all) => [...all.slice(0, -1), change(all.at(-1))]);
  }

  async function send(text) {
    setError("");
    setIsReplying(true);
    setMessages((all) => [
      ...all,
      { role: "user", text, steps: [] },
      { role: "assistant", text: "", steps: [] },
    ]);

    let finished = false;
    try {
      await streamMessage({
        message: text,
        sessionId,
        onEvent: (name, data) => {
          if (name === "RunCompleted") finished = true;
          if (name === "RunError") throw new Error(data.content);
          updateReply((reply) => applyEvent(reply, name, data));
        },
      });
      if (!finished) throw new Error("The reply stopped early");
    } catch (problem) {
      console.error(problem);
      setError("Something went wrong. Please send that again.");
    } finally {
      setIsReplying(false);
    }
  }

  // A new tab session: forget the id and start over.
  function newChat() {
    sessionStorage.removeItem(KEY);
    window.location.reload();
  }

  return { messages, isLoading, isReplying, error, send, newChat };
}
