import { useState, type ChangeEvent } from "react";
import { useTranslation } from "react-i18next";
import { attempt, post, unreachable } from "./api";

// Export and import (backend/fullscope/transfer/, format in docs/using/export-format.md).
export function Transfer() {
  const { t } = useTranslation();
  // Each section shows its own error, under its own button.
  const [exportError, setExportError] = useState("");
  const [importError, setImportError] = useState("");

  async function download() {
    const response = await fetch("/api/export").catch(() => null);
    if (!response?.ok) {
      setExportError(unreachable());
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
    setExportError("");
  }

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // the same file can be picked again after a fix
    if (!file) return;
    let data: unknown;
    try {
      data = JSON.parse(await file.text());
    } catch {
      setImportError(t("transfer.notJson"));
      return;
    }
    const error = await attempt(post("/api/import", data));
    if (error) setImportError(error);
    else window.location.reload(); // everything on the page changed
  }

  // Export and import sit apart: one is safe at any time, the other only on an empty install.
  return (
    <>
      <section className="flex flex-col items-start gap-2">
        <h2 className="text-lg font-semibold">{t("transfer.exportTitle")}</h2>
        <p className="text-muted">{t("transfer.exportHint")}</p>
        <button onClick={download} className="rounded border border-border px-3 py-1">
          {t("transfer.export")}
        </button>
        {exportError && (
          <p role="alert" className="text-danger">
            {exportError}
          </p>
        )}
      </section>
      <section className="flex flex-col items-start gap-2">
        <h2 className="text-lg font-semibold">{t("transfer.importTitle")}</h2>
        <p className="text-muted">{t("transfer.importHint")}</p>
        <label className="cursor-pointer rounded border border-border px-3 py-1 focus-within:outline-2 focus-within:outline-accent">
          {t("transfer.import")}
          <input type="file" accept=".json,application/json" onChange={upload} className="sr-only" />
        </label>
        {importError && (
          <p role="alert" className="text-danger">
            {importError}
          </p>
        )}
      </section>
    </>
  );
}
