// Talks to AgentOS. Knows about HTTP and events, not about React.

// Set VITE_API_URL when the backend is somewhere else. See .env.example.
const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const AGENT_ID = "travel-assistant";

/** Cut complete SSE events out of the text. Returns them and the unfinished rest. */
function takeEvents(text) {
  const blocks = text.split("\n\n");
  const rest = blocks.pop();
  const events = [];
  for (const block of blocks) {
    let name = "";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice("event:".length).trim();
      if (line.startsWith("data:")) data.push(line.slice("data:".length).trim());
    }
    if (data.length) events.push({ name, data: JSON.parse(data.join("\n")) });
  }
  return { events, rest };
}

/**
 * Send one message and call onEvent(name, data) for each event as it arrives.
 * Sending the same key again gets the first run back instead of starting another.
 */
export async function streamMessage({ message, sessionId, key, onEvent }) {
  const form = new FormData();
  form.append("message", message);
  form.append("session_id", sessionId);
  form.append("stream", "true");
  // AgentOS only checks the key on background runs.
  form.append("background", "true");

  const response = await fetch(`${API_URL}/agents/${AGENT_ID}/runs`, {
    method: "POST",
    headers: { "Idempotency-Key": key },
    body: form,
  });
  if (!response.ok) throw new Error(`The server answered ${response.status}`);

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const { events, rest } = takeEvents(buffer);
    buffer = rest;
    for (const { name, data } of events) onEvent(name, data);
  }
}

// run.content joins the text around tool calls with no space, so use the
// separate assistant messages when the run has them.
function replyText(run) {
  if (run.status === "ERROR") return run.content;
  const parts = (run.messages ?? [])
    .filter((m) => m.role === "assistant" && !m.from_history)
    .map((m) => m.content)
    .filter((content) => typeof content === "string" && content.trim());
  return parts.join("\n\n") || (run.content ?? "");
}

/** Earlier turns of this session as chat messages. A new session has none. */
export async function fetchHistory(sessionId) {
  const response = await fetch(
    `${API_URL}/sessions/${sessionId}/runs?type=agent`,
  );
  if (response.status === 404) return [];
  if (!response.ok) throw new Error(`The server answered ${response.status}`);

  const runs = await response.json();
  return runs.flatMap((run) => [
    { role: "user", text: run.run_input ?? "", steps: [] },
    { role: "assistant", text: replyText(run), steps: [] },
  ]);
}

/** The trip the agent has saved for this chat, or null. */
export async function fetchTrip(sessionId) {
  const response = await fetch(`${API_URL}/sessions/${sessionId}?type=agent`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`The server answered ${response.status}`);

  const session = await response.json();
  return session.session_state?.trip ?? null;
}
