import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import type { Account } from "./accounts";
import { attempt, send, today, unreachable, useList } from "./api";
import { categoryName, type Category } from "./categories";
import { AdjustmentForm, type AdjustmentValues } from "./flags";
import { amountInput, formatDate, parseAmount, type Parsed } from "./format";

// Entries API (backend/fullscope/entries/routes.py). Amounts are decimal strings.
// transit_out and transit_in: the halves of an own transfer on two dates (#138), made by imports only.
// adjustment: settles a flag (#138); its amount is signed, the change to the account's amount.
// split: I paid for others too (ADR-0024); `amount` is the total, `category_id` my share's.
export type Template = "expense" | "income" | "refund" | "transfer" | "split" | "transit_out" | "transit_in" | "adjustment";
const TEMPLATES: Template[] = ["expense", "income", "refund", "transfer", "split"];

export type Entry = {
  id: number;
  template: Template;
  date: string;
  note: string | null;
  account_id: number;
  amount: string;
  category_id: number | null;
  to_account_id: number | null;
  to_amount: string | null;
  split?: { people: { account_id: number; amount: string }[]; my_share: string } | null;
};

// A person's share of a split, as typed.
export type Share = { account_id: number | null; amount: string };

// One row per person: who, and their share unless the split is even.
export function PeopleRows({ people, rows, amounts, onChange }: { people: Account[]; rows: Share[]; amounts: boolean; onChange: (rows: Share[]) => void }) {
  const { t } = useTranslation();
  const set = (index: number, part: Partial<Share>) => onChange(rows.map((row, i) => (i === index ? { ...row, ...part } : row)));
  return (
    <div className="flex flex-col gap-2">
      {rows.map((row, i) => (
        <div key={i} className="flex flex-wrap items-center gap-2">
          <select
            name="person"
            aria-label={t("entry.split.person")}
            value={row.account_id ?? ""}
            onChange={(e) => set(i, { account_id: Number(e.target.value) })}
            required
            className={`${input} max-w-60`}
          >
            <option value="" disabled>
              {t("entry.split.choosePerson")}
            </option>
            {people
              .filter((p) => p.id === row.account_id || !rows.some((r) => r.account_id === p.id))
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
          </select>
          {amounts && (
            <input name="share" aria-label={t("entry.split.share")} inputMode="decimal" value={row.amount} onChange={(e) => set(i, { amount: e.target.value })} required className={`${input} w-28`} />
          )}
          {rows.length > 1 && (
            <button type="button" onClick={() => onChange(rows.filter((_, j) => j !== i))} className="text-sm text-muted hover:text-text">
              {t("entry.split.removePerson")}
            </button>
          )}
        </div>
      ))}
      {rows.length < people.length && (
        <button type="button" onClick={() => onChange([...rows, { account_id: null, amount: "" }])} className="self-start text-accent hover:underline">
          {t("entry.split.addPerson")}
        </button>
      )}
    </div>
  );
}

// Expense and refund take an expense category; income an income one (#119).
const wantsExpense = (template: Template) => template !== "income";
const isExpense = (category: Category) => category.parent_code.startsWith("6");

// The dates that already have a balance for this account: an entry on one is inside it (ADR-0015).
function useBalanceDates(accountId: number | null): string[] {
  // Kept with the account they belong to, so a previous account's dates never show.
  const [loaded, setLoaded] = useState<{ accountId: number; dates: string[] } | null>(null);
  useEffect(() => {
    if (accountId === null) return;
    fetch(`/api/accounts/${accountId}/balances`)
      .then((response) => (response.ok ? response.json() : []))
      .then((list: { date: string }[]) => setLoaded({ accountId, dates: list.map((b) => b.date) }))
      .catch(() => null); // no warning without the balances; the entry still saves
  }, [accountId]);
  return loaded !== null && loaded.accountId === accountId ? loaded.dates : [];
}

const field = "flex flex-col gap-1";
const input = "rounded border border-border bg-surface px-2 py-1";

// The split's fields: my share's category (none when I'm not in it), my share, and the people.
function SplitFields({ people, choices, entry, currency }: { people: Account[]; choices: Category[]; entry?: Entry; currency?: string }) {
  const { t } = useTranslation();
  const [even, setEven] = useState(false);
  const [category, setCategory] = useState(entry?.category_id ? String(entry.category_id) : "");
  const [rows, setRows] = useState<Share[]>(entry?.split?.people.map((p) => ({ account_id: p.account_id, amount: amountInput(p.amount) })) ?? [{ account_id: null, amount: "" }]);
  if (people.length === 0) {
    return (
      <p>
        {t("entry.split.noPeople", { currency })}{" "}
        <Link to="/accounts" className="text-accent hover:underline">
          {t("overview.toAccounts")}
        </Link>
      </p>
    );
  }
  return (
    <>
      <label className={field}>
        {t("entry.split.category")}
        <select name="category_id" value={category} onChange={(e) => setCategory(e.target.value)} className={input}>
          <option value="">{t("entry.split.notIn")}</option>
          {choices.map((c) => (
            <option key={c.id} value={c.id}>
              {categoryName(c)}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2">
        <input type="checkbox" name="even" checked={even} onChange={(e) => setEven(e.target.checked)} />
        {t("entry.split.even")}
      </label>
      {!even && category && (
        <label className={field}>
          {t("entry.split.mine", { currency })}
          <input name="my_share" inputMode="decimal" defaultValue={entry?.split ? amountInput(entry.split.my_share) : undefined} required className={`${input} self-start`} />
        </label>
      )}
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1">{t("entry.split.people", { currency })}</legend>
        <PeopleRows people={people} rows={rows} amounts={!even} onChange={setRows} />
      </fieldset>
    </>
  );
}

type SplitBody = { category_id?: number; split: { people: { account_id: number; amount?: string }[]; my_share?: string; even: boolean } };

// The split's part of the request, from the form's fields (ADR-0024, API in routes.py).
function splitBody(data: FormData): SplitBody | Extract<Parsed, { error: string }> {
  const even = data.has("even");
  const category = String(data.get("category_id"));
  const shares = even ? [] : data.getAll("share").map((v) => parseAmount(String(v)));
  const mine = even ? undefined : parseAmount(category ? String(data.get("my_share")) : "0");
  const typo = [...shares, ...(mine ? [mine] : [])].find((a) => "error" in a);
  if (typo && "error" in typo) return typo;
  const value = (a?: Parsed) => (a && "value" in a ? a.value : undefined);
  return {
    ...(category ? { category_id: Number(category) } : {}),
    split: { even, people: data.getAll("person").map((id, i) => ({ account_id: Number(id), amount: value(shares[i]) })), my_share: value(mine) },
  };
}

type FormProps = { entry?: Entry; accountId?: number };

// The form for one entry: new, or editing `entry` (its template stays, as the API requires).
export function EntryForm({ entry, accountId }: FormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { items: accounts, error: loadError, loaded } = useList<Account>("/api/accounts");
  const { items: categories } = useList<Category>("/api/categories");
  const [template, setTemplate] = useState<Template>(entry?.template ?? "expense");
  const [from, setFrom] = useState<number | null>(entry?.account_id ?? accountId ?? null);
  const [to, setTo] = useState<number | null>(entry?.to_account_id ?? null);
  const [date, setDate] = useState(entry?.date ?? today());
  const [error, setError] = useState("");
  // While a request runs, Save and Delete wait: a second click must not record it twice.
  const [saving, setSaving] = useState(false);

  // Until the accounts arrive, pick the first one once they do.
  const source = accounts.find((a) => a.id === from) ?? accounts[0];
  const target = accounts.find((a) => a.id === to && a.id !== source?.id) ?? accounts.find((a) => a.id !== source?.id);
  const transfer = template === "transfer";
  const isSplit = template === "split";
  const people = accounts.filter((a) => a.type === "person" && a.currency === source?.currency);
  const twoCurrencies = transfer && source && target && source.currency !== target.currency;
  // Hidden categories are left out, except the one this entry already uses.
  const choices = categories.filter((c) => isExpense(c) === wantsExpense(template) && (!c.hidden || c.id === entry?.category_id));
  const sourceBalances = useBalanceDates(source?.id ?? null);
  const targetBalances = useBalanceDates(transfer ? (target?.id ?? null) : null);
  const balanceOnDate = [...(sourceBalances.includes(date) ? [source] : []), ...(targetBalances.includes(date) ? [target] : [])];

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const amounts = ["amount", ...(twoCurrencies ? ["to_amount"] : [])].map((name) => parseAmount(String(data.get(name))));
    const typo = amounts.find((a) => "error" in a);
    if (typo && "error" in typo) return setError(t(typo.error));
    const [amount, toAmount] = amounts.map((a) => ("value" in a ? a.value : ""));
    const split = isSplit ? splitBody(data) : null;
    if (split && "error" in split) return setError(t(split.error));
    const body = {
      template,
      date: data.get("date"),
      note: data.get("note"),
      account_id: Number(data.get("account_id")),
      amount,
      ...(transfer ? { to_account_id: Number(data.get("to_account_id")) } : (split ?? { category_id: Number(data.get("category_id")) })),
      ...(twoCurrencies && { to_amount: toAmount }),
    };
    await finish(
      () => (entry ? send("PUT", `/api/entries/${entry.id}`, body) : send("POST", "/api/entries", body)),
      `/accounts/${body.account_id}`,
    );
  }

  async function remove() {
    if (!entry || !window.confirm(t("entry.confirmDelete"))) return;
    await finish(() => send("DELETE", `/api/entries/${entry.id}`), `/accounts/${entry.account_id}`);
  }

  async function finish(request: () => Promise<Response>, then: string) {
    if (saving) return;
    setSaving(true);
    const message = await attempt(request());
    setSaving(false);
    setError(message);
    if (!message) navigate(then);
  }

  if (loadError) {
    return (
      <p role="alert" className="text-danger">
        {loadError}
      </p>
    );
  }
  if (!loaded) return null;
  if (accounts.length === 0) {
    return (
      <section className="flex flex-col items-start gap-3">
        <p>{t("entry.noAccounts")}</p>
        <Link to="/accounts" className="rounded-md bg-accent px-4 py-2 font-semibold text-bg">
          {t("overview.toAccounts")}
        </Link>
      </section>
    );
  }
  // Back to where the form was opened from: the account's page, else the overview.
  const back = entry ? `/accounts/${entry.account_id}` : accountId ? `/accounts/${accountId}` : "/";

  return (
    <form onSubmit={save} className="flex max-w-md flex-col gap-5">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 font-semibold">{t("entry.what")}</legend>
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          {TEMPLATES.map((option) => (
            <label key={option} className="flex items-center gap-2">
              <input
                type="radio"
                name="template"
                value={option}
                checked={template === option}
                disabled={entry !== undefined && option !== entry.template}
                onChange={() => setTemplate(option)}
              />
              {t(`entry.templates.${option}`)}
            </label>
          ))}
        </div>
      </fieldset>
      <label className={field}>
        {t("entry.date")}
        <input name="date" type="date" value={date} onChange={(e) => setDate(e.target.value)} required className={`${input} self-start`} />
      </label>
      <label className={field}>
        {t(transfer ? "entry.from" : "entry.account")}
        <select name="account_id" value={source?.id} onChange={(e) => setFrom(Number(e.target.value))} className={input}>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name} ({a.currency})
            </option>
          ))}
        </select>
      </label>
      {transfer ? (
        <label className={field}>
          {t("entry.to")}
          <select name="to_account_id" value={target?.id} onChange={(e) => setTo(Number(e.target.value))} className={input}>
            {accounts
              .filter((a) => a.id !== source?.id)
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.currency})
                </option>
              ))}
          </select>
        </label>
      ) : isSplit ? null : (
        <label className={field}>
          {t("entry.category")}
          <select name="category_id" key={`${template}-${choices.length}`} defaultValue={entry?.category_id ?? undefined} required className={input}>
            {choices.map((c) => (
              <option key={c.id} value={c.id}>
                {categoryName(c)}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className={field}>
        {t(twoCurrencies ? "entry.amountSent" : isSplit ? "entry.split.total" : "entry.amount", { currency: source?.currency })}
        <input name="amount" inputMode="decimal" defaultValue={entry && amountInput(entry.amount)} required className={`${input} self-start`} />
      </label>
      {twoCurrencies && (
        <label className={field}>
          {t("entry.amountReceived", { currency: target.currency })}
          <input name="to_amount" inputMode="decimal" defaultValue={entry?.to_amount ? amountInput(entry.to_amount) : undefined} required className={`${input} self-start`} />
        </label>
      )}
      {isSplit && <SplitFields key={source?.id} people={people} choices={choices} entry={entry} currency={source?.currency} />}
      <label className={field}>
        {t("entry.note")}
        <input name="note" defaultValue={entry?.note ?? ""} maxLength={1000} className={input} />
      </label>
      {balanceOnDate.length > 0 && (
        <p className="text-warning">{t("entry.balanceOnDate", { account: balanceOnDate.map((a) => a?.name).join(", "), date: formatDate(date) })}</p>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-4">
        <button type="submit" disabled={saving} className="rounded bg-accent px-3 py-1 font-semibold text-bg disabled:opacity-60">
          {t("entry.save")}
        </button>
        <Link to={back} className="px-3 py-1">
          {t("common.cancel")}
        </Link>
        {entry && (
          <button type="button" onClick={remove} disabled={saving} className="ml-auto text-sm text-muted hover:text-text disabled:opacity-60">
            {t("common.delete")}
          </button>
        )}
      </div>
    </form>
  );
}

// An adjustment has its own form (flags.tsx); back to its account's page once saved.
function EditAdjustment({ entry }: { entry: Entry }) {
  const navigate = useNavigate();
  const { items: accounts } = useList<Account>("/api/accounts");
  const account = accounts.find((a) => a.id === entry.account_id);
  if (!account) return null;
  const back = `/accounts/${account.id}`;
  async function save(values: AdjustmentValues): Promise<string> {
    const message = await attempt(send("PUT", `/api/entries/${entry.id}`, { template: "adjustment", account_id: entry.account_id, ...values }));
    if (!message) navigate(back);
    return message;
  }
  return <AdjustmentForm account={account} initial={entry} onSave={save} onCancel={() => navigate(back)} />;
}

// Loads the entry to edit, then shows its form.
export function EditEntry({ id }: { id: string }) {
  const { t } = useTranslation();
  const [entry, setEntry] = useState<Entry | null | "missing">(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`/api/entries/${id}`)
      .then((response) => (response.status === 404 ? "missing" : response.ok ? response.json() : Promise.reject(new Error())))
      .then(setEntry)
      .catch(() => setError(unreachable()));
  }, [id]);

  if (error) {
    return (
      <p role="alert" className="text-danger">
        {error}
      </p>
    );
  }
  if (entry === "missing") return <h1 className="text-xl font-semibold">{t("entry.notFound")}</h1>;
  if (entry === null) return null;
  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">{t("entry.editTitle")}</h1>
      {entry.template === "adjustment" ? <EditAdjustment entry={entry} /> : <EntryForm entry={entry} />}
    </>
  );
}
