import { useState } from "react";

export default function Composer({ onSend, disabled, welcome }) {
  const [text, setText] = useState("");

  function submit(event) {
    event.preventDefault();
    const message = text.trim();
    if (!message || disabled) return;
    setText("");
    onSend(message);
  }

  // Enter sends, Shift+Enter adds a line. Enter while composing text is left alone.
  function onKeyDown(event) {
    if (event.key !== "Enter" || event.shiftKey) return;
    if (event.nativeEvent.isComposing) return;
    submit(event);
  }

  return (
    <form className="composer" onSubmit={submit}>
      <textarea
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        rows={welcome ? 3 : 1}
        placeholder={
          welcome
            ? "I'm planning a 7-day trip to Manali in January. I love local food, hidden cafés, scenic hikes, and want to avoid crowds...."
            : "Ask a follow-up"
        }
        aria-label="Your message"
        autoFocus
      />
      <button className="pill" disabled={disabled || !text.trim()}>
        {welcome ? "Find my stay" : "Send"}
      </button>
    </form>
  );
}
