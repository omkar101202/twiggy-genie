import { useCallback, useEffect, useState } from "react";
import { createToken, listTokens, revokeToken } from "../../../api/tokens.js";

// The user's live keys, plus create and revoke. `created` holds the one-time raw key right after creating.
// Loads only once the section is opened (`enabled`).
export function useTokens(enabled) {
  const [tokens, setTokens] = useState(null);
  const [error, setError] = useState(null);
  const [created, setCreated] = useState(null);

  const reload = useCallback(() => listTokens().then(setTokens).catch(setError), []);

  useEffect(() => {
    if (enabled && tokens === null) reload();
  }, [enabled, tokens, reload]);

  async function create(label) {
    setError(null);
    try {
      setCreated(await createToken(label));
      await reload();
    } catch (e) {
      setError(e);
    }
  }

  async function revoke(id) {
    setError(null);
    try {
      await revokeToken(id);
      if (created?.id === id) setCreated(null);
      await reload();
    } catch (e) {
      setError(e);
    }
  }

  return { tokens, error, created, dismissCreated: () => setCreated(null), create, revoke };
}
