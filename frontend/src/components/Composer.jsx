import { useState } from "react";

import { COPY } from "../copy.js";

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
        placeholder={welcome ? COPY.firstPlaceholder : COPY.followUpPlaceholder}
        aria-label={COPY.inputLabel}
        autoFocus
      />
      <button className="pill" disabled={disabled || !text.trim()}>
        {welcome ? COPY.firstSend : COPY.followUpSend}
      </button>
    </form>
  );
}
