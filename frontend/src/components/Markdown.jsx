import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Links open in a new tab, so the chat stays where it is.
function Link({ node, ...props }) {
  return <a {...props} target="_blank" rel="noreferrer" />;
}

// The agent's reply, formatted. Raw HTML is not rendered, and images are left
// out so a reply cannot make the browser load an address on its own.
export default function Markdown({ text }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{ a: Link }}
        disallowedElements={["img"]}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
