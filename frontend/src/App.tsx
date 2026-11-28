import { useCallback, useEffect, useState } from "react";
import { AuthForm, post, setupFields, signInFields, type AuthStatus } from "./auth";

export default function App() {
  const [status, setStatus] = useState<AuthStatus | "loading" | "down">("loading");

  const refresh = useCallback(() => {
    fetch("/api/auth/status")
      .then((response) => (response.ok ? response.json() : "down"))
      .then(setStatus)
      .catch(() => setStatus("down"));
  }, []);

  useEffect(refresh, [refresh]);

  async function signOut() {
    await post("/api/auth/logout");
    refresh();
  }

  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">Fullscope</h1>
      {status === "loading" && <p className="mt-2">Loading…</p>}
      {status === "down" && <p className="mt-2">Can't reach the Fullscope server.</p>}
      {typeof status === "object" && status.setup_needed && (
        <AuthForm title="Create your account" path="/api/auth/setup" fields={setupFields} onDone={refresh} />
      )}
      {typeof status === "object" && !status.setup_needed && !status.signed_in && (
        <AuthForm title="Sign in" path="/api/auth/login" fields={signInFields} onDone={refresh} />
      )}
      {typeof status === "object" && status.signed_in && (
        <button onClick={signOut} className="mt-4 rounded border px-3 py-1">
          Sign out
        </button>
      )}
    </main>
  );
}
