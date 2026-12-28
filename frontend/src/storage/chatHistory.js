// The list of past chats, kept in this browser only. There is no sign-in, so the
// server must not list chats. Messages stay on the server.

const KEY = "travel-chats";
const TITLE_LENGTH = 80;

/** Newest first. Unreadable or blocked storage gives an empty list. */
export function listChats() {
  try {
    const chats = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(chats)
      ? chats.filter((chat) => chat?.id && typeof chat.title === "string")
      : [];
  } catch {
    return [];
  }
}

function write(chats) {
  try {
    localStorage.setItem(KEY, JSON.stringify(chats));
  } catch {
    // Storage is full or blocked: the list lasts until the page closes.
  }
  return chats;
}

/** Add a chat or move it to the top. It keeps the title it already has. */
export function saveChat(id, title) {
  const chats = listChats();
  const chat = {
    id,
    title:
      chats.find((old) => old.id === id)?.title ?? title.slice(0, TITLE_LENGTH),
    updatedAt: Date.now(),
  };
  return write([chat, ...chats.filter((old) => old.id !== id)]);
}

/** Change a listed chat's title. Its place and date stay as they are. */
export function renameChat(id, title) {
  return write(
    listChats().map((chat) =>
      chat.id === id
        ? { ...chat, title: title.slice(0, TITLE_LENGTH) }
        : chat,
    ),
  );
}

/** Forget a chat in this browser. The server still has it. */
export function removeChat(id) {
  return write(listChats().filter((chat) => chat.id !== id));
}
