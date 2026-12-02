import { useState, type ChangeEvent } from "react";
import { useTranslation } from "react-i18next";
import { attempt, post, unreachable } from "./api";

// Export and import (backend/fullscope/transfer/, format in docs/export-format.md).
export function Transfer() {
  const { t } = useTranslation();
  const [message, setMessage] = useState("");

  async function download() {
    const response = await fetch("/api/export").catch(() => null);
    if (!response?.ok) {
      setMessage(unreachable());
      return;
    }
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "fullscope-export.json";
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    URL.revokeObjectURL(url);
    setMessage("");
  }

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // the same file can be picked again after a fix
    if (!file) return;
    let data: unknown;
    try {
      data = JSON.parse(await file.text());
    } catch {
      setMessage(t("transfer.notJson"));
      return;
    }
    const error = await attempt(post("/api/import", data));
    if (error) setMessage(error);
    else window.location.reload(); // everything on the page changed
  }

  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">{t("transfer.title")}</h2>
      <p>{t("transfer.hint")}</p>
      <div className="flex gap-2">
        <button onClick={download} className="rounded border border-border px-3 py-1">
          {t("transfer.export")}
        </button>
        <label className="rounded border border-border px-3 py-1">
          {t("transfer.import")}
          <input type="file" accept=".json,application/json" onChange={upload} className="sr-only" />
        </label>
      </div>
      {message && (
        <p role="alert" className="text-danger">
          {message}
        </p>
      )}
    </section>
  );
}
