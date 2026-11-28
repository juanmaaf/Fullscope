import { useCallback, useEffect, useState } from "react";
import { Accounts } from "./accounts";
import { post, unreachable } from "./api";
import { AuthForm, setupFields, signInFields, type AuthStatus } from "./auth";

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
    // If the server is down, refresh() says so.
    await post("/api/auth/logout").catch(() => null);
    refresh();
  }

  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">Fullscope</h1>
      {status === "loading" && <p className="mt-2">Loading…</p>}
      {status === "down" && <p className="mt-2">{unreachable}</p>}
      {typeof status === "object" && status.setup_needed && (
        <AuthForm title="Create your account" path="/api/auth/setup" fields={setupFields} onDone={refresh} />
      )}
      {typeof status === "object" && !status.setup_needed && !status.signed_in && (
        <AuthForm title="Sign in" path="/api/auth/login" fields={signInFields} onDone={refresh} />
      )}
      {typeof status === "object" && status.signed_in && (
        <>
          <button onClick={signOut} className="mt-4 rounded border px-3 py-1">
            Sign out
          </button>
          <Accounts />
        </>
      )}
    </main>
  );
}
