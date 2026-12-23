import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import Button from "../../../components/ui/Button.jsx";
import Card from "../../../components/ui/Card.jsx";
import ErrorMessage from "../../../components/ui/ErrorMessage.jsx";
import Loading from "../../../components/ui/Loading.jsx";
import TextField from "../../../components/ui/TextField.jsx";
import NewTokenPanel from "./NewTokenPanel.jsx";
import TokenRow from "./TokenRow.jsx";
import { useTokens } from "./useTokens.js";

// Bottom of the Profile page, closed by default: create, copy and revoke keys for the user's own AI app.
// /profile#connect (the footer's "Connect your AI assistant") opens it and scrolls to it.
export default function TokensSection() {
  const { hash } = useLocation();
  const [open, setOpen] = useState(hash === "#connect");
  const box = useRef(null);
  useEffect(() => {
    if (hash === "#connect") {
      setOpen(true);
      box.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [hash]);
  const { tokens, error, created, dismissCreated, create, revoke } = useTokens(open);
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleCreate(e) {
    e.preventDefault();
    setBusy(true);
    await create(label.trim());
    setLabel("");
    setBusy(false);
  }

  return (
    <Card className="mt-6 max-w-xl">
      <span id="connect" ref={box} className="block scroll-mt-24" />
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between text-left"
      >
        <span className="text-base font-semibold text-gray-800">Advanced: connect your own AI assistant</span>
        <span className="text-gray-400">{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="mt-4">
          <p className="text-sm text-gray-600">
            Most people don't need this. Genie works without it. If you use an app like Claude Desktop, you can
            connect it to Twiggy once so it can search and order for you. You can turn it off here any time.
          </p>

          <form onSubmit={handleCreate} className="mt-4 flex items-end gap-3">
            <div className="flex-1">
              <TextField label="Name (optional)" value={label} onChange={setLabel} placeholder="e.g. Claude Desktop" maxLength={60} />
            </div>
            <Button type="submit" disabled={busy}>
              {busy ? "Creating…" : "Create key"}
            </Button>
          </form>

          <div className="mt-4 space-y-3">
            <ErrorMessage error={error} />
            {created && <NewTokenPanel token={created} onDone={dismissCreated} />}
            {!tokens && !error && <Loading />}
            {tokens && tokens.length === 0 && <p className="text-sm text-gray-500">No keys yet.</p>}
            {tokens && tokens.length > 0 && (
              <ul className="divide-y divide-gray-100">
                {tokens.map((t) => (
                  <TokenRow key={t.id} token={t} onRevoke={revoke} />
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
