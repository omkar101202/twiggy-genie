import { useState } from "react";
import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import PasswordField from "../../components/ui/PasswordField.jsx";
import TextField from "../../components/ui/TextField.jsx";

// The email + password form shared by the login and sign-up pages.
export default function AuthForm({ submitLabel, passwordAutoComplete, onSubmit }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setShowPassword(false); // hidden again when sent, so the browser's password manager still sees a password
    setBusy(true);
    setError(null);
    try {
      await onSubmit(email, password);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4 text-left">
      <TextField label="Email" type="email" autoComplete="email" value={email} onChange={setEmail} required />
      <PasswordField
        label="Password"
        autoComplete={passwordAutoComplete}
        value={password}
        onChange={setPassword}
        reveal={showPassword}
        onRevealChange={setShowPassword}
        required
      />
      <ErrorMessage error={error} />
      <Button type="submit" disabled={busy} className="w-full">
        {busy ? "Please wait…" : submitLabel}
      </Button>
    </form>
  );
}
