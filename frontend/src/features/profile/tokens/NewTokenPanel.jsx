import { mcpUrl } from "../../../api/tokens.js";
import CopyButton from "../../../components/ui/CopyButton.jsx";

function CodeLine({ text }) {
  return (
    <div className="flex items-start gap-2">
      <code className="block flex-1 overflow-x-auto whitespace-pre rounded-md bg-gray-900 px-3 py-2 text-xs text-gray-100">
        {text}
      </code>
      <CopyButton text={text} />
    </div>
  );
}

// Shown once, right after creating a key: the key itself and ready-made settings for the assistant.
export default function NewTokenPanel({ token, onDone }) {
  const url = mcpUrl();
  const claudeCode = `claude mcp add --transport http twiggy ${url} --header "Authorization: Bearer ${token.token}"`;
  const json = JSON.stringify(
    { mcpServers: { twiggy: { type: "http", url, headers: { Authorization: `Bearer ${token.token}` } } } },
    null,
    2,
  );

  return (
    <div className="space-y-3 rounded-xl border border-green-200 bg-green-50 p-4">
      <p className="text-sm font-semibold text-green-900">
        Key "{token.label}" created. Copy it now: it won't be shown again.
      </p>
      <CodeLine text={token.token} />
      <p className="text-xs font-medium text-gray-700">Claude Code command:</p>
      <CodeLine text={claudeCode} />
      <p className="text-xs font-medium text-gray-700">Other apps (JSON settings):</p>
      <CodeLine text={json} />
      <p className="text-xs text-gray-600">
        Address: {url}. Expires {new Date(token.expires_at).toLocaleDateString()}.
      </p>
      <button type="button" onClick={onDone} className="text-sm font-medium text-green-800 hover:underline">
        I've copied it
      </button>
    </div>
  );
}
