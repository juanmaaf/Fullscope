import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { FundsPage, type Funds } from "./funds";
import i18n from "./i18n";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-06-15T12:00:00"));
});
afterEach(async () => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  await i18n.changeLanguage("en");
});

const world: Funds["funds"][number] = {
  account_id: 3,
  name: "World fund",
  currency: "EUR",
  value: "1300.00",
  cost: "1100.00",
  gain: "200.00",
  value_date: "2026-05-31",
  entries: [7, 9],
  entries_since: 1,
  rate: null,
  rate_date: null,
  base: { value: "1300.00", cost: "1100.00", gain: "200.00" },
};
const dollars = {
  ...world,
  account_id: 4,
  name: "Dollar fund",
  currency: "USD",
  value: "100.00",
  cost: "120.00",
  gain: "-20.00",
  entries: [8],
  entries_since: 0,
  rate: "0.9",
  rate_date: "2026-05-01",
  base: { value: "90.00", cost: "108.00", gain: "-18.00" },
};
const two: Funds = { funds: [dollars, world], totals: { currency: "EUR", value: "1390.00", cost: "1208.00", gain: "182.00", incomplete: [] } };

function renderWith(body: Funds | null, base: string | null = "EUR") {
  const fetchMock = vi.fn(() => (body ? Promise.resolve(new Response(JSON.stringify(body))) : Promise.reject(new TypeError("offline"))));
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <Routes>
        <Route element={<Outlet context={base ?? undefined} />}>
          <Route index element={<FundsPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
  return fetchMock;
}

const rowOf = (name: string) => screen.getByRole("row", { name: new RegExp(`^${name}`) });

test("it leads with today's value, then the cost and the gain", async () => {
  const fetchMock = renderWith(two);
  expect(screen.getByText("Loading…")).toBeTruthy();
  expect(await screen.findByText("Value on Jun 15, 2026. Cost €1,208.00, unrealised gain €182.00.")).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith("/api/funds?on=2026-06-15");
  const total = within(rowOf("Total")).getAllByRole("cell");
  expect(total.map((cell) => cell.textContent)).toEqual(["€1,390.00", "€1,208.00", "+€182.00"]);
});

test("each figure leads to the records behind it", async () => {
  renderWith(two);
  expect((await screen.findByRole("link", { name: "World fund" })).getAttribute("href")).toBe("/accounts/3");
  const [value, cost, gain] = within(rowOf("World fund")).getAllByRole("cell");
  expect(value.textContent).toBe("€1,300.00on May 31, 2026and 1 entry since");
  expect(within(cost).getByRole("link", { name: "2 entries" }).getAttribute("href")).toBe("/journal?account=3");
  expect(gain.textContent).toBe("+€200.00");
});

test("a foreign fund shows its own amounts under the translation, and the rate", async () => {
  renderWith(two);
  await screen.findByText("× 0.9 (rate of May 1, 2026)");
  const [value, , gain] = within(rowOf("Dollar fund")).getAllByRole("cell");
  expect(value.textContent).toBe("€90.00$100.00on May 31, 2026");
  expect(gain.textContent).toBe("-€18.00-$20.00");
});

test("a fund with no rate is left out and named, with the way to add one", async () => {
  const missing = { ...dollars, rate: null, rate_date: null, base: null };
  renderWith({ funds: [missing, world], totals: { ...two.totals!, incomplete: ["USD"] } });
  expect((await screen.findByRole("alert")).textContent).toContain("no exchange rate for USD");
  expect(screen.getByRole("link", { name: "Exchange rates" }).getAttribute("href")).toBe("/rates");
  expect(within(rowOf("Dollar fund")).getByText("No rate: not in the total")).toBeTruthy();
  expect(within(rowOf("Dollar fund")).getByText("$100.00")).toBeTruthy();
});

test("a total loss says so in words", async () => {
  renderWith({ ...two, totals: { ...two.totals!, gain: "-12.50" } });
  expect(await screen.findByText(/unrealised loss €12\.50\./)).toBeTruthy();
});

test("a fund with only a value, and one with only entries, say so", async () => {
  renderWith({ ...two, funds: [{ ...world, entries: [], entries_since: 0 }, { ...world, account_id: 5, name: "New fund", value_date: null }] });
  expect(await screen.findByText("No entries: same as the value")).toBeTruthy();
  expect(within(rowOf("New fund")).getAllByRole("cell")[0].textContent).toBe("€1,300.00No value yet");
});

test("with no funds it leads to the accounts", async () => {
  renderWith({ funds: [], totals: { ...two.totals!, value: "0.00", cost: "0.00", gain: "0.00" } });
  expect(await screen.findByText("No fund has a value or a purchase yet.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Go to Accounts" }).getAttribute("href")).toBe("/accounts");
});

test("it says when the server can't be reached", async () => {
  renderWith(null);
  expect((await screen.findByRole("alert")).textContent).toBe("Can't reach the Fullscope server.");
});

test("without a base currency it asks nothing yet", () => {
  expect(renderWith(two, null)).not.toHaveBeenCalled();
});

test("in Spanish", async () => {
  await i18n.changeLanguage("es");
  renderWith(two);
  expect(await screen.findByRole("heading", { name: "Fondos y planes de pensiones" })).toBeTruthy();
  expect(screen.getByText(/plusvalía latente 182,00/)).toBeTruthy();
});
