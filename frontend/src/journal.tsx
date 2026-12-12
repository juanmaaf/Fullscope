import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router";
import type { Account } from "./accounts";
import { attempt, send, unreachable, useList } from "./api";
import { categoryName, type Category } from "./categories";
import type { Entry } from "./entries";
import { formatAmount, formatChange, formatDate } from "./format";
import i18n from "./i18n";
import { owed } from "./networth";

// The journal (#120): every entry, and each one's postings with their PGC codes (ADR-0016).
// API: backend/fullscope/entries/routes.py.

type Posting = {
  account_id: number | null;
  category_id: number | null;
  code: string;
  name: string | null; // the user's own name; null: translated here
  currency: string;
  amount: string; // positive = debit
};
// bank_texts: the bank's text of each imported row linked to the entry, two for an own transfer (#137).
type EntryWithPostings = Entry & { postings: Posting[]; bank_texts: { label: string; extra: string }[] };
type Page = { entries: Entry[]; more: boolean };

const EXCHANGE = "135.";

// A system account's name; exchange accounts (135.USD) name their currency (ADR-0021).
// i18next splits keys on ".", so "520.TC" is stored as "520_TC".
export function systemName(code: string): string {
  if (code.startsWith(EXCHANGE)) return i18n.t("systemNames.135", { currency: code.slice(EXCHANGE.length) });
  return i18n.t(`systemNames.${code.replace(".", "_")}` as "systemNames.572", { defaultValue: code });
}

const isFundFee = (entry: Entry) => entry.template === "redemption" && entry.category_id !== null;

// One line saying what happened: "Groceries, from Bank".
function describe(entry: Entry, accounts: Account[], categories: Category[]): string {
  const account = (id: number | null) => accounts.find((a) => a.id === id)?.name ?? "";
  const category = categories.find((c) => c.id === entry.category_id);
  // A fee taken by selling units of a fund reads as the expense it is (ADR-0018).
  return i18n.t(`journal.summary.${isFundFee(entry) ? "expense" : entry.template}`, {
    account: account(entry.account_id),
    to: account(entry.to_account_id),
    category: category ? categoryName(category) : "",
  });
}

// The halves of an own transfer on two dates (#138): edited only by deleting them.
export const inTransit = (entry: Entry) => entry.template === "transit_out" || entry.template === "transit_in";

// Spending shows its minus, money in its plus; a transfer, also out of a fund, only moves money, so it has no sign.
function amountOf(entry: Entry, accounts: Account[]): string {
  const account = accounts.find((a) => a.id === entry.account_id);
  const currency = account?.currency ?? "";
  if (entry.template === "expense" || entry.template === "split" || isFundFee(entry)) return formatChange(`-${entry.amount}`, currency);
  // An adjustment's amount is the change to what the account holds or owes; a debt it raises reads as money out.
  if (entry.template === "adjustment") return formatChange(account?.kind === "liability" ? owed(entry.amount) : entry.amount, currency);
  if (["transfer", "redemption", "switch"].includes(entry.template) || inTransit(entry)) return formatAmount(entry.amount, currency);
  return formatChange(entry.amount, currency);
}

export function Journal() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const account = params.get("account") ?? "";
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  // Rows need the accounts: their names, and the currency each amount is formatted in.
  const { items: accounts, error: accountsError, loaded: accountsLoaded } = useList<Account>("/api/accounts");
  const { items: categories } = useList<Category>("/api/categories");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [more, setMore] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [listError, setListError] = useState("");
  const error = listError || accountsError;
  // Only the latest request counts: typing a date sends one per keystroke, and answers can cross.
  const request = useRef<AbortController | null>(null);

  // From `offset` on: 0 replaces the list, more appends the next page.
  const load = useCallback(
    (offset: number) => {
      request.current?.abort();
      const controller = new AbortController();
      request.current = controller;
      const query = new URLSearchParams({ offset: String(offset) });
      if (account) query.set("account_id", account);
      if (from) query.set("from", from);
      if (to) query.set("to", to);
      fetch(`/api/entries?${query}`, { signal: controller.signal })
        .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
        .then((page: Page) => {
          if (controller.signal.aborted) return;
          setEntries((shown) => (offset ? [...shown, ...page.entries] : page.entries));
          setMore(page.more);
          setLoaded(true);
          setListError("");
        })
        .catch(() => {
          if (!controller.signal.aborted) setListError(unreachable());
        });
    },
    [account, from, to],
  );
  useEffect(() => {
    load(0);
    return () => request.current?.abort();
  }, [load]);

  // Filters live in the URL, so a link or a reload keeps them.
  function filter(key: string, value: string) {
    setParams(
      (current) => {
        if (value) current.set(key, value);
        else current.delete(key);
        return current;
      },
      { replace: true },
    );
  }

  const filtered = account || from || to;
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t("journal.title")}</h1>
      <div className="flex flex-wrap items-end gap-4">
        <label className="flex flex-col gap-1">
          {t("journal.account")}
          <select value={account} onChange={(e) => filter("account", e.target.value)} className="rounded border border-border bg-surface px-2 py-1">
            <option value="">{t("journal.allAccounts")}</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {t("journal.from")}
          <input type="date" value={from} onChange={(e) => filter("from", e.target.value)} className="rounded border border-border bg-surface px-2 py-1" />
        </label>
        <label className="flex flex-col gap-1">
          {t("journal.to")}
          <input type="date" value={to} onChange={(e) => filter("to", e.target.value)} className="rounded border border-border bg-surface px-2 py-1" />
        </label>
      </div>
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      {loaded && accountsLoaded && entries.length === 0 && (
        <p className="text-muted">
          {filtered ? (
            t("journal.noneHere")
          ) : (
            <>
              {t("journal.none")}{" "}
              <Link to="/entries/new" className="text-accent hover:underline">
                {t("entry.add")}
              </Link>
            </>
          )}
        </p>
      )}
      {accountsLoaded && entries.length > 0 && (
        <table className="w-full">
          <thead className="text-left text-sm text-muted">
            <tr>
              <th className="py-2 pr-4 font-normal">{t("journal.date")}</th>
              <th className="py-2 pr-4 font-normal">{t("journal.what")}</th>
              <th className="py-2 pr-4 text-right font-normal">{t("journal.amount")}</th>
              <th className="hidden py-2 font-normal sm:table-cell">{t("journal.note")}</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.id} className="border-t border-border">
                <td className="py-2 pr-4 whitespace-nowrap">{formatDate(entry.date)}</td>
                <td className="py-2 pr-4">
                  <Link to={`/journal/${entry.id}`} className="text-accent hover:underline">
                    {describe(entry, accounts, categories)}
                  </Link>
                </td>
                <td className="py-2 pr-4 text-right whitespace-nowrap">{amountOf(entry, accounts)}</td>
                <td className="hidden py-2 text-muted sm:table-cell">{entry.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {more && (
        <button type="button" onClick={() => load(entries.length)} className="self-start text-accent hover:underline">
          {t("journal.older")}
        </button>
      )}
    </div>
  );
}

// One entry: what happened, then each posting under Debit or Credit.
export function JournalEntry({ id }: { id: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { items: accounts } = useList<Account>("/api/accounts");
  const { items: categories } = useList<Category>("/api/categories");
  const [entry, setEntry] = useState<EntryWithPostings | null | "missing">(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`/api/entries/${id}`)
      .then((response) => (response.status === 404 ? "missing" : response.ok ? response.json() : Promise.reject(new Error())))
      .then(setEntry)
      .catch(() => setError(unreachable()));
  }, [id]);

  async function remove() {
    const question = entry && entry !== "missing" && inTransit(entry) ? "entry.confirmDeleteTransit" : "entry.confirmDelete";
    if (!window.confirm(t(question))) return;
    const message = await attempt(send("DELETE", `/api/entries/${id}`));
    setError(message);
    if (!message) navigate("/journal");
  }

  const label = (p: Posting) => {
    if (p.name !== null) return p.name;
    const category = categories.find((c) => c.id === p.category_id);
    return category ? categoryName(category) : systemName(p.code);
  };

  if (entry === "missing") {
    return (
      <section className="flex flex-col gap-2">
        <h1 className="text-xl font-semibold">{t("entry.notFound")}</h1>
        <Link to="/journal" className="text-accent hover:underline">
          {t("journal.back")}
        </Link>
      </section>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      {entry && (
        <>
          <header className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold">{describe(entry, accounts, categories)}</h1>
            <p className="text-muted">
              {t(`entry.templates.${entry.template}`)}, {formatDate(entry.date)}
            </p>
            {entry.note && <p>{entry.note}</p>}
            {entry.bank_texts.map((text, i) => (
              <p key={i} className="text-sm text-muted">
                {t("journal.bankText")}: {text.label}
                {text.extra && <span className="block">{text.extra}</span>}
              </p>
            ))}
          </header>
          <table className="w-full max-w-2xl">
            <thead className="text-left text-sm text-muted">
              <tr>
                <th className="py-2 pr-4 font-normal">{t("journal.accountOrCategory")}</th>
                <th className="py-2 pr-4 font-normal">{t("journal.code")}</th>
                <th className="py-2 pr-4 text-right font-normal">{t("journal.debit")}</th>
                <th className="py-2 text-right font-normal">{t("journal.credit")}</th>
              </tr>
            </thead>
            <tbody>
              {entry.postings.map((p, i) => {
                const credit = p.amount.startsWith("-");
                const amount = formatAmount(credit ? p.amount.slice(1) : p.amount, p.currency);
                return (
                  <tr key={i} className="border-t border-border">
                    <td className="py-2 pr-4">{label(p)}</td>
                    <td className="py-2 pr-4">{p.code}</td>
                    <td className="py-2 pr-4 text-right whitespace-nowrap">{credit ? "" : amount}</td>
                    <td className="py-2 text-right whitespace-nowrap">{credit ? amount : ""}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="flex flex-wrap items-center gap-4">
            {!inTransit(entry) && (
              <Link to={`/entries/${entry.id}`} className="text-accent hover:underline">
                {t("journal.edit")}
              </Link>
            )}
            <button type="button" onClick={remove} className="text-sm text-muted hover:text-text">
              {t("common.delete")}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
