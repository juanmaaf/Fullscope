import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import type { Account } from "./accounts";
import { attempt, send, unreachable, useList } from "./api";
import { categoryName, type Category } from "./categories";
import { PeopleRows, type Share, type Template } from "./entries";
import { addAmounts, formatAmount, formatChange, formatDate, parseAmount } from "./format";
import { TEXT_MAX } from "./rules";

// Importing a bank file (#134, #135, #136, #137): upload, review each row (filled from its
// suggestion, or paired with the other leg of an own transfer), confirm, record the closing
// balance, undo. API: backend/fullscope/imports/routes.py.

// The banks and brokers whose files Fullscope reads (backend: SOURCES in imports/service.py).
const SOURCES = ["caixabank", "inversis", "revolut"] as const;
type Source = (typeof SOURCES)[number];
type Batch = {
  id: number;
  account_id: number;
  source: Source;
  currency: string; // the account's: every amount of the import is in it
  first_date: string;
  last_date: string;
  balance_misses: string[]; // days whose movements don't add up to the file's balance
  closing_balance: string | null; // null: the file's last day doesn't tell one
  balance_recorded: boolean;
  // Days before the last where you recorded another balance than the file's (#180).
  balance_offers: { date: string; recorded: string; file: string; status: "open" | "accepted" | "declined" }[];
  row_count: number;
  to_review: number;
};
type Row = {
  id: number;
  date: string;
  label: string;
  extra: string;
  amount: string;
  balance: string;
  conflict_with_id: number | null;
  entry_id: number | null;
  skipped: boolean;
  suggestion: Suggestion | null; // open rows only
  bizum: boolean; // never suggested: always chosen by hand
  several_pairs: boolean; // matches more than one transfer leg: the user chooses
};
// A transfer's other leg: an open row of another import, or a transfer already in the journal.
type Pair = { row_id: number | null; entry_id: number | null; account_id: number; date: string; label: string | null };
type Suggestion = {
  template: Template;
  category_id: number | null;
  to_account_id: number | null;
  source: "transfer_match" | "rule" | "built_in" | "last_time";
  rule_id: number | null; // source "rule"
  rule_text: string | null;
  pair: Pair | null; // source "transfer_match"
};
type Detail = Batch & { rows: Row[] };
type Upload = { batch: Batch | null; new: number; already_imported: number; conflicts: number };
// shares: a split's people as typed; my share is what the row leaves (ADR-0024).
type Choice = { template: Template; category_id?: number; to_account_id?: number; pair?: Pair; shares?: Share[] };
// After a category is chosen by hand: "Always use it for rows containing <text>?"
// `before`: the rule that suggested something else, which the new rule must come before.
type Offer = { rowId: number; categoryId: number; text: string; before: number | null };

const fromSuggestion = (s: Suggestion): Choice =>
  s.template === "transfer"
    ? { template: s.template, to_account_id: s.to_account_id ?? undefined, pair: s.pair ?? undefined }
    : { template: s.template, category_id: s.category_id ?? undefined };
const samePair = (a?: Pair, b?: Pair) => a?.row_id === b?.row_id && a?.entry_id === b?.entry_id;
const pairKey = (pair: Pair) => (pair.row_id !== null ? `row-${pair.row_id}` : `entry-${pair.entry_id}`);
const sameChoice = (a: Choice | undefined, b: Choice) =>
  a?.template === b.template && a.category_id === b.category_id && a.to_account_id === b.to_account_id && samePair(a.pair, b.pair);

// My share of a money-out row split with these people: its amount less theirs, null while a share isn't a number.
function myShare(row: Row, shares: Share[]): string | null {
  const parsed = shares.map((s) => parseAmount(s.amount));
  const values = parsed.flatMap((p) => ("value" in p ? [p.value] : []));
  return values.length < parsed.length ? null : addAmounts([row.amount.slice(1), ...values.map((v) => `-${v}`)]);
}
const positive = (value: string) => !value.startsWith("-") && /[1-9]/.test(value);

// What confirm sends for a split row, null while it is incomplete: every share is a person and
// a positive amount, and my share, whatever is left, is not negative and has a category if above 0.
function splitOf(row: Row, choice: Choice) {
  const shares = choice.shares ?? [];
  const mine = myShare(row, shares);
  if (mine === null || mine.startsWith("-") || shares.length === 0) return null;
  if (positive(mine) && choice.category_id === undefined) return null;
  const people = shares.map((s) => ({ account_id: s.account_id, amount: parseAmount(s.amount) }));
  if (people.some((p) => p.account_id === null || !("value" in p.amount) || !positive(p.amount.value))) return null;
  return {
    category_id: positive(mine) ? choice.category_id : undefined,
    split: { my_share: mine, people: people.map((p) => ({ account_id: p.account_id, amount: "value" in p.amount ? p.amount.value : "" })) },
  };
}

// What confirm sends for a row: the pair as its id, a split's shares as the API takes them.
const toSend = (row: Row, { pair, shares, ...choice }: Choice) => ({
  ...choice,
  pair_row_id: pair?.row_id ?? undefined,
  pair_entry_id: pair?.entry_id ?? undefined,
  ...(choice.template === "split" ? splitOf(row, { ...choice, shares }) : {}),
});

// The rows' choices, the ticked rows, and what each row was filled with from its suggestion.
type Review = { choices: Record<number, Choice>; selected: Set<number>; filled: Record<number, Choice> };
const noReview: Review = { choices: {}, selected: new Set(), filled: {} };

// A suggestion fills a row with no choice yet and ticks it. A row still as it was filled (the
// user hasn't changed it) follows a new suggestion, ticked or not as it was. A choice the user
// made is never touched.
function fillFromSuggestions(review: Review, rows: Row[]): Review {
  const choices = { ...review.choices };
  const selected = new Set(review.selected);
  const filled = { ...review.filled };
  for (const row of rows) {
    if (row.suggestion === null) continue;
    const next = fromSuggestion(row.suggestion);
    const was = filled[row.id];
    if (was === undefined) {
      if (row.id in choices) continue;
      selected.add(row.id);
    } else if (!sameChoice(choices[row.id], was) || sameChoice(was, next)) continue;
    choices[row.id] = next;
    filled[row.id] = next;
  }
  return { choices, selected, filled };
}

const input = "rounded border border-border bg-surface px-2 py-1";
// A select is as wide as its longest option: capped, so one long name can't widen every row
// of the review table (#192). The open list still shows full names.
const rowSelect = `${input} max-w-60`;
const primary = "rounded bg-accent px-3 py-1 font-semibold text-bg disabled:opacity-60";

// The kinds of entry a row can become: its sign says whether money came in or went out.
const templatesFor = (amount: string): Template[] => (amount.startsWith("-") ? ["expense", "split", "transfer"] : ["income", "refund", "transfer"]);
const wantsExpense = (template: Template) => template !== "income";
const isExpense = (category: Category) => category.parent_code.startsWith("6");

export function Imports() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { items: accounts, loaded: accountsLoaded } = useList<Account>("/api/accounts");
  // An account's flag links here with ?account= to import its missing file (#138).
  const [params] = useSearchParams();
  const { items: batches, error: listError, loaded } = useList<Batch>("/api/imports");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [sending, setSending] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [account, setAccount] = useState(params.get("account") ?? "");
  const [sourceChoice, setSourceChoice] = useState<Source | null>(null);
  const chosen = account || String(accounts[0]?.id ?? "");
  // By default, the source of the account's latest import (batches come newest first).
  const source = sourceChoice ?? batches.find((b) => String(b.account_id) === chosen)?.source ?? "caixabank";

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (file === null) return;
    setSending(true);
    setNotice("");
    const path = `/api/accounts/${chosen}/imports?source=${source}`;
    // The file goes as the raw body: no form encoding (#134).
    const response = await fetch(path, { method: "POST", body: file }).catch(() => null);
    setSending(false);
    if (response === null) return setError(unreachable());
    if (!response.ok) return setError(await attempt(Promise.resolve(response)));
    setError("");
    const result: Upload = await response.json();
    if (result.batch === null) return setNotice(t("imports.nothingNew"));
    navigate(`/imports/${result.batch.id}`, { state: t("imports.uploaded", { count: result.new, known: result.already_imported, conflicts: result.conflicts }) });
  }

  const accountName = (id: number) => accounts.find((a) => a.id === id)?.name ?? "";
  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-2xl font-semibold">{t("imports.title")}</h1>
      <form onSubmit={upload} className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">{t("imports.importFile")}</h2>
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1">
            {t("imports.account")}
            <select
              name="account"
              value={chosen}
              onChange={(e) => {
                setAccount(e.target.value);
                setSourceChoice(null);
              }}
              required
              className={input}
            >
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.currency})
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            {t("imports.source")}
            <select name="source" value={source} onChange={(e) => setSourceChoice(e.target.value as Source)} className={input}>
              {SOURCES.map((s) => (
                <option key={s} value={s}>
                  {t(`imports.sources.${s}`)}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            {t("imports.file")}
            <input type="file" accept=".xls,.xlsx,.csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" />
          </label>
          <button type="submit" disabled={sending || file === null || accounts.length === 0} className={primary}>
            {t("imports.import")}
          </button>
        </div>
        <p className="text-sm text-muted">{t(`imports.format.${source}`)}</p>
        {accountsLoaded && accounts.length === 0 && (
          <p className="text-muted">
            {t("imports.noAccounts")}{" "}
            <Link to="/accounts" className="text-accent hover:underline">
              {t("imports.addAccount")}
            </Link>
          </p>
        )}
      </form>
      {(error || listError) && (
        <p role="alert" className="text-danger">
          {error || listError}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {loaded && batches.length === 0 && <p className="text-muted">{t("imports.none")}</p>}
      {batches.length > 0 && (
        <table className="w-full">
          <thead className="text-left text-sm text-muted">
            <tr>
              <th className="py-2 pr-4 font-normal">{t("imports.period")}</th>
              <th className="py-2 pr-4 font-normal">{t("imports.account")}</th>
              <th className="py-2 pr-4 text-right font-normal">{t("imports.rows")}</th>
              <th className="py-2 font-normal">{t("imports.state")}</th>
            </tr>
          </thead>
          <tbody>
            {batches.map((batch) => (
              <tr key={batch.id} className="border-t border-border">
                <td className="py-2 pr-4">
                  <Link to={`/imports/${batch.id}`} className="text-accent hover:underline">
                    {t("imports.dates", { from: formatDate(batch.first_date), to: formatDate(batch.last_date) })}
                  </Link>
                </td>
                <td className="py-2 pr-4">{accountName(batch.account_id)}</td>
                <td className="py-2 pr-4 text-right">{batch.row_count}</td>
                <td className="py-2">{batch.to_review ? t("imports.toReview", { count: batch.to_review }) : t("imports.done")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// One import: each row with its choice, then the closing balance.
export function ImportView({ id }: { id: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const uploaded = useLocation().state as string | null;
  const { items: accounts } = useList<Account>("/api/accounts");
  const { items: categories } = useList<Category>("/api/categories");
  const [batch, setBatch] = useState<Detail | null | "missing">(null);
  const [review, setReview] = useState<Review>(noReview);
  const { choices, selected } = review;
  const [offer, setOffer] = useState<Offer | null>(null);
  // A tied row about to be confirmed as a new transfer to an account it could pair with.
  const [duplicate, setDuplicate] = useState<{ rowId: number; count: number } | null>(null);
  const addAsNew = useRef(new Set<number>());
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(() => {
    fetch(`/api/imports/${id}`)
      .then((response) => (response.status === 404 ? "missing" : response.ok ? response.json() : Promise.reject(new Error())))
      .then((loaded: Detail | "missing") => {
        setBatch(loaded);
        if (loaded !== "missing") setReview((old) => fillFromSuggestions(old, loaded.rows));
      })
      .catch(() => setError(unreachable()));
  }, [id]);
  useEffect(load, [load]);

  if (batch === "missing") {
    return (
      <section className="flex flex-col gap-2">
        <h1 className="text-xl font-semibold">{t("imports.notFound")}</h1>
        <Link to="/imports" className="text-accent hover:underline">
          {t("imports.back")}
        </Link>
      </section>
    );
  }
  if (batch === null) return error ? <p role="alert" className="text-danger">{error}</p> : null;

  const account = accounts.find((a) => a.id === batch.account_id);
  const currency = batch.currency;
  const open = (row: Row) => row.entry_id === null && !row.skipped;

  // Changing a row's choice ticks it: it's ready to confirm.
  function choose(row: Row, choice: Choice) {
    // A new choice drops the duplicate warning and the "Add as new" answer for this row.
    if (duplicate?.rowId === row.id) setDuplicate(null);
    addAsNew.current.delete(row.id);
    setReview({ ...review, choices: { ...choices, [row.id]: choice }, selected: new Set(selected).add(row.id) });
    // A category chosen by hand, other than the suggestion's, offers a rule. Bizum rows never
    // get one: a rule wouldn't apply to them.
    const suggested = row.suggestion && choice.category_id === row.suggestion.category_id;
    if (choice.category_id !== undefined && choice.template !== "split" && !suggested && !row.bizum)
      setOffer({ rowId: row.id, categoryId: choice.category_id, text: row.label, before: row.suggestion?.rule_id ?? null });
    else if (offer?.rowId === row.id) setOffer(null);
  }

  async function addRule(text: string) {
    if (!offer) return;
    // Correcting one of your rules: the new rule goes just before it, or that rule would still win.
    const message = await attempt(send("POST", "/api/rules", { text, category_id: offer.categoryId, before_id: offer.before }));
    setError(message);
    if (message) return;
    setOffer(null);
    setNotice(t("imports.ruleAdded", { text: text.trim() }));
    load(); // the new rule fills the rows it matches
  }

  function tick(row: Row, on: boolean) {
    const next = new Set(selected);
    if (on) next.add(row.id);
    else next.delete(row.id);
    setReview({ ...review, selected: next });
  }

  async function act(request: Promise<Response>) {
    const message = await attempt(request);
    setError(message);
    if (!message) {
      setReview((old) => ({ ...old, selected: new Set() }));
      setOffer(null);
      load();
    }
  }

  // The pairs chosen on the other rows: one leg pairs once.
  const takenPairs = (rowId: number) =>
    new Set(Object.entries(choices).flatMap(([other, choice]) => (Number(other) !== rowId && choice.pair ? [pairKey(choice.pair)] : [])));

  // Confirm waits until every ticked row has its category or other account.
  const rowOf = (rowId: number) => (batch as Detail).rows.find((r) => r.id === rowId) as Row;
  const complete = (row: Row, choice?: Choice) =>
    choice?.template === "split" ? splitOf(row, choice) !== null : choice?.category_id !== undefined || choice?.to_account_id !== undefined;
  const ready = selected.size > 0 && [...selected].every((rowId) => complete(rowOf(rowId), choices[rowId]));
  // A tied row confirmed as a transfer with no pair can duplicate one already there: ask first.
  async function confirm() {
    for (const rowId of selected) {
      const choice = choices[rowId];
      const row = (batch as Detail).rows.find((r) => r.id === rowId);
      if (!row?.several_pairs || choice.template !== "transfer" || choice.pair || addAsNew.current.has(rowId)) continue;
      const response = await fetch(`/api/imports/${id}/rows/${rowId}/pairs`).catch(() => null);
      const pairs: Pair[] = response?.ok ? await response.json() : [];
      const taken = takenPairs(rowId);
      const count = pairs.filter((p) => p.account_id === choice.to_account_id && !taken.has(pairKey(p))).length;
      if (count > 0) {
        setDuplicate({ rowId, count });
        return;
      }
    }
    confirmNow();
  }
  const confirmNow = () =>
    act(send("POST", `/api/imports/${id}/confirm`, { rows: [...selected].map((rowId) => ({ row_id: rowId, ...toSend(rowOf(rowId), choices[rowId]) })) }));
  const skip = (rowIds: number[], back = false) => act(send("POST", `/api/imports/${id}/${back ? "unskip" : "skip"}`, { row_ids: rowIds }));

  async function undo() {
    if (!window.confirm(t("imports.confirmUndo"))) return;
    const message = await attempt(send("DELETE", `/api/imports/${id}`));
    setError(message);
    if (!message) navigate("/imports");
  }

  // The day's check shows on its last row.
  const lastOfDay = (i: number) => batch.rows[i + 1]?.date !== batch.rows[i].date;
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold">
            {t("imports.heading", { account: account?.name ?? "", from: formatDate(batch.first_date), to: formatDate(batch.last_date) })}
          </h1>
          <p className="text-muted">{batch.to_review ? t("imports.toReviewOf", { count: batch.to_review, total: batch.row_count }) : t("imports.allReviewed")}</p>
        </div>
        <button type="button" onClick={undo} className="text-sm text-muted hover:text-text">
          {t("imports.undo")}
        </button>
      </header>
      {(notice || uploaded) && <p role="status">{notice || uploaded}</p>}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      {/* Scrolls on its own at phone width, so the page doesn't. */}
      <div className="overflow-x-auto">
      <table className="w-full">
        <thead className="text-left text-sm text-muted">
          <tr>
            <th className="py-2 pr-2 font-normal">
              <span className="sr-only">{t("imports.select")}</span>
            </th>
            <th className="py-2 pr-4 font-normal">{t("imports.date")}</th>
            <th className="py-2 pr-4 font-normal">{t("imports.bankText")}</th>
            <th className="py-2 pr-4 text-right font-normal">{t("imports.amount")}</th>
            <th className="py-2 pr-4 text-right font-normal">{t("imports.balance")}</th>
            <th className="py-2 font-normal">{t("imports.entry")}</th>
          </tr>
        </thead>
        <tbody>
          {batch.rows.map((row, i) => (
            <tr key={row.id} className={`border-t border-border align-top ${open(row) ? "" : "text-muted"}`}>
              <td className="py-2 pr-2">
                {open(row) && (
                  <input type="checkbox" checked={selected.has(row.id)} onChange={(e) => tick(row, e.target.checked)} aria-label={t("imports.selectRow", { label: row.label })} />
                )}
              </td>
              <td className="py-2 pr-4 whitespace-nowrap">{formatDate(row.date)}</td>
              <td className="py-2 pr-4">
                {row.label}
                {row.extra && <span className="block text-sm text-muted">{row.extra}</span>}
                {row.conflict_with_id !== null && open(row) && <span className="block text-sm">{t("imports.conflict")}</span>}
              </td>
              <td className="py-2 pr-4 text-right whitespace-nowrap">{formatChange(row.amount, currency)}</td>
              <td className="py-2 pr-4 text-right whitespace-nowrap">
                {formatAmount(row.balance, currency)}
                {lastOfDay(i) && batch.balance_misses.includes(row.date) && <span className="block text-sm font-semibold">{t("imports.miss")}</span>}
              </td>
              <td className="py-2">
                {row.entry_id !== null && (
                  <Link to={`/journal/${row.entry_id}`} className="text-accent hover:underline">
                    {t("imports.inJournal")}
                  </Link>
                )}
                {row.skipped && (
                  <span className="flex flex-wrap gap-3">
                    {t("imports.skipped")}
                    <button type="button" onClick={() => skip([row.id], true)} className="text-accent hover:underline">
                      {t("imports.unskip")}
                    </button>
                  </span>
                )}
                {open(row) && (
                  <RowChoice
                    row={row}
                    pairsUrl={`/api/imports/${id}/rows/${row.id}/pairs`}
                    taken={takenPairs(row.id)}
                    choice={choices[row.id]}
                    accounts={accounts.filter((a) => a.id !== batch.account_id && a.currency === currency)}
                    categories={categories}
                    people={accounts.filter((a) => a.type === "person" && a.currency === currency)}
                    currency={currency}
                    onChoose={(c) => choose(row, c)}
                    duplicate={duplicate?.rowId === row.id ? duplicate.count : 0}
                    onAddAsNew={() => {
                      addAsNew.current.add(row.id);
                      setDuplicate(null);
                      confirm();
                    }}
                  />
                )}
                {open(row) && offer?.rowId === row.id && (
                  <RuleOffer key={`${offer.rowId}-${offer.categoryId}`} offer={offer} category={categories.find((c) => c.id === offer.categoryId)} onAdd={addRule} onDecline={() => setOffer(null)} />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      {batch.to_review > 0 && (
        <div className="flex flex-wrap items-center gap-4">
          <button type="button" onClick={confirm} disabled={!ready} className={primary}>
            {t("imports.confirm", { count: selected.size })}
          </button>
          <button type="button" onClick={() => skip([...selected])} disabled={selected.size === 0} className="text-sm text-muted hover:text-text disabled:opacity-60">
            {t("imports.skipSelected")}
          </button>
        </div>
      )}
      <BalanceOffers batch={batch} currency={currency} onChange={load} />
      <ClosingBalance batch={batch} currency={currency} onChange={load} />
    </div>
  );
}

type RowChoiceProps = { row: Row; pairsUrl: string; taken: Set<string>; choice?: Choice; accounts: Account[]; categories: Category[]; people: Account[]; currency: string; onChoose: (choice: Choice) => void; duplicate: number; onAddAsNew: () => void };

function RowChoice({ row, pairsUrl, taken, choice, accounts, categories, people, currency, onChoose, duplicate, onAddAsNew }: RowChoiceProps) {
  const { t } = useTranslation();
  const templates = templatesFor(row.amount);
  const template = choice?.template ?? templates[0];
  const moneyIn = !row.amount.startsWith("-");
  const shares = choice?.shares ?? [{ account_id: null, amount: "" }];
  const mine = template === "split" ? myShare(row, shares) : null;
  const options = categories.filter((c) => !c.hidden && isExpense(c) === wantsExpense(template));
  const pairText = usePairText();
  const suggestion = row.suggestion;
  // The source shows while the choice is still the suggestion's.
  const source = suggestion && sameChoice(choice, fromSuggestion(suggestion)) ? suggestion : null;
  return (
    <span className="flex flex-col gap-1">
      <span className="flex flex-wrap gap-2">
        <select aria-label={t("imports.kind")} value={template} onChange={(e) => onChoose({ template: e.target.value as Template })} className={input}>
          {templates.map((k) => (
            <option key={k} value={k}>
              {k === "transfer" ? t(moneyIn ? "imports.transferFrom" : "imports.transferTo") : t(`entry.templates.${k}`)}
            </option>
          ))}
        </select>
        {template === "transfer" ? (
          <select aria-label={t("imports.otherAccount")} value={choice?.to_account_id ?? ""} onChange={(e) => onChoose({ template, to_account_id: Number(e.target.value) })} className={rowSelect}>
            <option value="" disabled>
              {t("imports.chooseAccount")}
            </option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        ) : mine !== null && !positive(mine) ? null : (
          <select aria-label={t("entry.category")} value={choice?.category_id ?? ""} onChange={(e) => onChoose({ template, category_id: Number(e.target.value), shares: choice?.shares })} className={rowSelect}>
            <option value="" disabled>
              {t("imports.chooseCategory")}
            </option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {categoryName(c)}
              </option>
            ))}
          </select>
        )}
      </span>
      {template === "split" &&
        (people.length === 0 ? (
          <span className="text-sm text-muted">{t("entry.split.noPeople", { currency })}</span>
        ) : (
          <>
            <PeopleRows people={people} rows={shares} amounts onChange={(next) => onChoose({ template, category_id: choice?.category_id, shares: next })} />
            {mine !== null && <span className="text-sm text-muted">{t("entry.split.mineLeft", { amount: formatAmount(mine, currency) })}</span>}
          </>
        ))}
      {choice?.pair ? (
        <span className="text-sm text-muted">{pairText(choice.pair)}</span>
      ) : (
        source && (
          <span className="text-sm text-muted">
            {source.source === "rule" ? t("imports.fromRule", { text: source.rule_text }) : source.source === "built_in" ? t("imports.fromBuiltIn", { text: source.rule_text }) : t("imports.fromLastTime")}
          </span>
        )
      )}
      {row.several_pairs && !choice && <span className="text-sm text-muted">{t("imports.severalPairs")}</span>}
      {row.bizum && !choice && <span className="text-sm text-muted">{t("imports.bizum")}</span>}
      {(template === "transfer" || row.several_pairs) && (
        <PairPicker url={pairsUrl} taken={taken} accounts={accounts} chosen={choice?.pair} duplicate={duplicate} onAddAsNew={onAddAsNew} onPick={(pair) => onChoose({ template: "transfer", to_account_id: pair.account_id, pair })} />
      )}
    </span>
  );
}

// "Matches the 6 Mar row: TRANSFER FROM BANK", or a transfer already in the journal.
function usePairText() {
  const { t } = useTranslation();
  return (pair: Pair) => {
    const date = formatDate(pair.date);
    const text = pair.row_id !== null ? t("imports.matchesRow", { date }) : t("imports.matchesEntry", { date });
    return pair.label ? `${text}: ${pair.label}` : text;
  };
}

// The rows and transfers this row can pair with, any date, nearest first; loaded when asked.
// Those chosen on other rows (`taken`) are left out.
type PairPickerProps = { url: string; taken: Set<string>; accounts: Account[]; chosen?: Pair; duplicate: number; onAddAsNew: () => void; onPick: (pair: Pair) => void };

function PairPicker({ url, taken, accounts, chosen, duplicate, onAddAsNew, onPick }: PairPickerProps) {
  const { t } = useTranslation();
  const pairText = usePairText();
  const [pairs, setPairs] = useState<Pair[] | null>(null);
  const [error, setError] = useState("");
  // The "Pair with" button goes once clicked: what replaces it takes the focus, only then.
  const focusNext = useRef(false);
  const focusOnce = (element: HTMLElement | null) => {
    if (element && focusNext.current) {
      focusNext.current = false;
      element.focus();
    }
  };
  async function open() {
    focusNext.current = true;
    const response = await fetch(url).catch(() => null);
    if (response?.ok) setPairs(await response.json());
    else setError(unreachable());
  }
  // A tied row about to be confirmed as a duplicate: ask before.
  const warning = duplicate > 0 && (
    <span role="alert" className="flex flex-wrap items-center gap-3 text-sm text-danger">
      {t("imports.duplicate", { count: duplicate })}
      {pairs === null && (
        <button type="button" onClick={open} className="text-accent hover:underline">
          {t("imports.pair")}
        </button>
      )}
      <button type="button" onClick={onAddAsNew} className="text-accent hover:underline">
        {t("imports.addAsNew")}
      </button>
    </span>
  );
  function content() {
    if (pairs === null)
      return (
        <span className="flex flex-col gap-1">
          <button type="button" onClick={open} className="self-start text-sm text-accent hover:underline">
            {t("imports.pairWith")}
          </button>
          {error && (
            <span role="alert" className="text-sm text-danger">
              {error}
            </span>
          )}
        </span>
      );
    const free = pairs.filter((pair) => !taken.has(pairKey(pair)));
    if (free.length === 0)
      return (
        <span role="status" tabIndex={-1} ref={focusOnce} className="text-sm text-muted">
          {t(pairs.length === 0 ? "imports.noPairs" : "imports.pairsTaken")}
        </span>
      );
    const chosenKey = chosen ? pairKey(chosen) : "";
    return (
      <select ref={focusOnce} aria-label={t("imports.pairWith")} value={free.some((p) => pairKey(p) === chosenKey) ? chosenKey : ""} onChange={(e) => onPick(free.find((p) => pairKey(p) === e.target.value)!)} className={rowSelect}>
        <option value="" disabled>
          {t("imports.choosePair")}
        </option>
        {free.map((pair) => (
          <option key={pairKey(pair)} value={pairKey(pair)}>
            {accounts.find((a) => a.id === pair.account_id)?.name ?? ""} · {pairText(pair)}
          </option>
        ))}
      </select>
    );
  }
  return (
    <span className="flex flex-col gap-1">
      {warning}
      {content()}
    </span>
  );
}

function RuleOffer({ offer, category, onAdd, onDecline }: { offer: Offer; category?: Category; onAdd: (text: string) => void; onDecline: () => void }) {
  const { t } = useTranslation();
  const [text, setText] = useState(offer.text.slice(0, TEXT_MAX));
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onAdd(text);
  }
  return (
    <form onSubmit={submit} className="mt-2 flex flex-wrap items-center gap-2 text-sm">
      <label className="flex flex-wrap items-center gap-2">
        {t("imports.offer", { category: category ? categoryName(category) : "" })}
        <input value={text} onChange={(e) => setText(e.target.value)} required maxLength={TEXT_MAX} className={input} />
      </label>
      <button type="submit" disabled={!text.trim()} className="rounded border border-border px-3 py-1 disabled:opacity-60">
        {t("imports.addRule")}
      </button>
      <button type="button" onClick={onDecline} className="text-muted hover:text-text">
        {t("imports.noThanks")}
      </button>
    </form>
  );
}

// A balance you typed on a day of the file, often the day's opening, offered as the file's
// end of day (#180). Undoing the import puts yours back.
function BalanceOffers({ batch, currency, onChange }: { batch: Detail; currency: string; onChange: () => void }) {
  const { t } = useTranslation();
  const [error, setError] = useState("");
  const open = batch.balance_offers.filter((offer) => offer.status === "open");
  if (open.length === 0) return null;

  async function answer(on: string, accept: boolean) {
    const message = await attempt(send("PUT", `/api/imports/${batch.id}/balance-offers/${on}`, { accept }));
    setError(message);
    if (!message) onChange();
  }

  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{t("imports.offers")}</h2>
      {open.map((offer) => (
        <div key={offer.date} className="flex flex-wrap items-center gap-4">
          <p>{t("imports.different", { yours: formatAmount(offer.recorded, currency), file: formatAmount(offer.file, currency), date: formatDate(offer.date) })}</p>
          <button type="button" onClick={() => answer(offer.date, false)} className="rounded border border-border px-3 py-1">
            {t("imports.keepMine")}
          </button>
          <button type="button" onClick={() => answer(offer.date, true)} className={primary}>
            {t("imports.useFile")}
          </button>
        </div>
      ))}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

type Conflict = { yours: string; file: string };

// The file's last balance becomes the account's balance on the import's last date.
function ClosingBalance({ batch, currency, onChange }: { batch: Detail; currency: string; onChange: () => void }) {
  const { t } = useTranslation();
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [outcome, setOutcome] = useState<"recorded" | "kept" | null>(null);
  const [error, setError] = useState("");
  const on = formatDate(batch.last_date);

  async function record(replace: boolean) {
    const response = await send("PUT", `/api/imports/${batch.id}/closing-balance`, { replace }).catch(() => null);
    if (response === null) return setError(unreachable());
    if (response.status === 409) {
      // A different balance on that date; a closed month (#139) answers 409 too, without one.
      const body: { detail: Partial<Conflict> } = await response.clone().json();
      const { yours, file } = body.detail;
      if (yours !== undefined && file !== undefined) return setConflict({ yours, file });
    }
    if (!response.ok) return setError(await attempt(Promise.resolve(response)));
    setConflict(null);
    setOutcome("recorded");
    onChange();
  }

  let content;
  if (batch.closing_balance === null) {
    content = (
      <p>
        {t("imports.noClosing")}{" "}
        <Link to={`/accounts/${batch.account_id}`} className="text-accent hover:underline">
          {t("imports.toAccount")}
        </Link>
      </p>
    );
  } else if (batch.balance_recorded || outcome === "recorded") {
    content = <p>{t("imports.recorded", { amount: formatAmount(batch.closing_balance, currency), date: on })}</p>;
  } else if (outcome === "kept") {
    content = <p>{t("imports.kept")}</p>;
  } else if (conflict) {
    content = (
      <div className="flex flex-col gap-3">
        <p>{t("imports.different", { yours: formatAmount(conflict.yours, currency), file: formatAmount(conflict.file, currency), date: on })}</p>
        <div className="flex flex-wrap gap-4">
          <button type="button" onClick={() => setOutcome("kept")} className="rounded border border-border px-3 py-1">
            {t("imports.keepMine")}
          </button>
          <button type="button" onClick={() => record(true)} className={primary}>
            {t("imports.useFile")}
          </button>
        </div>
      </div>
    );
  } else {
    content = (
      <div className="flex flex-wrap items-center gap-4">
        <p>{t("imports.fileEnds", { amount: formatAmount(batch.closing_balance, currency), date: on })}</p>
        <button type="button" onClick={() => record(false)} className="rounded border border-border px-3 py-1">
          {t("imports.record")}
        </button>
      </div>
    );
  }
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{t("imports.closing")}</h2>
      {content}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </section>
  );
}
