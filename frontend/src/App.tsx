import { useEffect, useState } from "react";

type Status = "checking" | "ok" | "down";

// V0 skeleton: shows that the SPA reaches the API.
export default function App() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    fetch("/api/health")
      .then((response) => setStatus(response.ok ? "ok" : "down"))
      .catch(() => setStatus("down"));
  }, []);

  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">Fullscope</h1>
      <p className="mt-2">API: {status}</p>
    </main>
  );
}
