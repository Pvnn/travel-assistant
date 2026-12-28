// The chat's state: messages, whether a reply is on its way, and errors.
import { useEffect, useState } from "react";

import {
  fetchHistory,
  fetchTrip,
  streamMessage,
} from "../api/streamClient.js";
import * as history from "../storage/chatHistory.js";
import { titleFromTrip } from "../storage/chatTitle.js";

const KEY = "travel-session-id";

// The open chat is remembered per tab, so two tabs do not fight over it.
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
    case "RunContent": {
      if (!data.content) return reply;
      // Text from before and after a tool call gets its own paragraph.
      const gap = reply.newParagraph ? "\n\n" : "";
      return {
        ...reply,
        text: reply.text + gap + data.content,
        newParagraph: false,
      };
    }
    case "ToolCallStarted": {
      const step = {
        id: data.tool.tool_call_id,
        name: data.tool.tool_name,
        done: false,
      };
      return {
        ...reply,
        steps: [...reply.steps, step],
        newParagraph: reply.text !== "",
      };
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
  const [sessionId, setSessionId] = useState(loadSessionId);
  const [chats, setChats] = useState(history.listChats);
  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isReplying, setIsReplying] = useState(false);
  const [error, setError] = useState("");

  // A failure here is not shown: the chat keeps the title it has.
  async function refreshTitle(id) {
    try {
      const title = titleFromTrip(await fetchTrip(id));
      if (title) setChats(history.renameChat(id, title));
    } catch (problem) {
      console.warn(problem);
    }
  }

  useEffect(() => {
    // False once another chat is opened, so a late answer is ignored.
    let current = true;
    fetchHistory(sessionId)
      .then((loaded) => {
        if (!current) return;
        setMessages(loaded);
        const listed = history.listChats().some((c) => c.id === sessionId);
        if (loaded.length && !listed) {
          setChats(history.saveChat(sessionId, loaded[0].text));
        }
        if (loaded.length) refreshTitle(sessionId);
        if (!loaded.length && listed) {
          setError("This chat is no longer available.");
        }
      })
      .catch(() => {
        if (current) {
          setError("Could not load the chat. Is the server running?");
        }
      })
      .finally(() => {
        if (current) setIsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [sessionId]);

  // The reply being written is always the last message.
  function updateReply(change) {
    setMessages((all) => [...all.slice(0, -1), change(all.at(-1))]);
  }

  async function send(text) {
    setError("");
    setIsReplying(true);
    setChats(history.saveChat(sessionId, text));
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
    // Also after a failed reply: the trip may have been saved before it failed.
    refreshTitle(sessionId);
  }

  // Not while a reply is streaming: it would be written into the wrong chat.
  function openChat(id) {
    if (isReplying || id === sessionId) return;
    sessionStorage.setItem(KEY, id);
    setMessages([]);
    setError("");
    setIsLoading(true);
    setSessionId(id);
  }

  function newChat() {
    openChat(crypto.randomUUID());
  }

  function removeChat(id) {
    if (isReplying) return;
    setChats(history.removeChat(id));
    if (id === sessionId) newChat();
  }

  return {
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
  };
}
