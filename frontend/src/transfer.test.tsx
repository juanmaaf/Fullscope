import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Transfer } from "./transfer";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function pick(content: string) {
  const file = new File([content], "export.json", { type: "application/json" });
  fireEvent.change(screen.getByLabelText("Import…"), { target: { files: [file] } });
}

test("export and import each say what they do", () => {
  vi.stubGlobal("fetch", vi.fn());
  render(<Transfer />);
  expect(screen.getByRole("heading", { name: "Export" })).toBeTruthy();
  expect(screen.getByText("Saves all your data to one JSON file.")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Import" })).toBeTruthy();
  expect(screen.getByText("Only works on an empty Fullscope: no accounts, rates or base currency.")).toBeTruthy();
});

test("an export error shows under Export, not Import", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  render(<Transfer />);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toBe("Can't reach the Fullscope server.");
  expect(alert.parentElement).toBe(screen.getByRole("heading", { name: "Export" }).parentElement);
});

test("an import error shows under Import", async () => {
  vi.stubGlobal("fetch", vi.fn());
  render(<Transfer />);
  pick("not json");
  const alert = await screen.findByRole("alert");
  expect(alert.parentElement).toBe(screen.getByRole("heading", { name: "Import" }).parentElement);
});

test("shows why an import was refused", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ detail: "Import only works on an empty Fullscope." }), { status: 409 }),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<Transfer />);
  pick('{"format": "fullscope", "version": 1}');
  expect((await screen.findByRole("alert")).textContent).toBe("Import only works on an empty Fullscope.");
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/import",
    expect.objectContaining({ method: "POST", body: '{"format":"fullscope","version":1}' }),
  );
});

test("does not send a file that isn't JSON", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  render(<Transfer />);
  pick("not json");
  expect((await screen.findByRole("alert")).textContent).toBe("This file isn't a Fullscope export (not JSON).");
  expect(fetchMock).not.toHaveBeenCalled();
});

test("export downloads the file under the server's name", async () => {
  const headers = { "Content-Disposition": 'attachment; filename="fullscope-export-2026-01-31.json"' };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { headers })));
  vi.stubGlobal("URL", { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    expect(this.download).toBe("fullscope-export-2026-01-31.json");
  });
  render(<Transfer />);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await vi.waitFor(() => expect(click).toHaveBeenCalled());
});
