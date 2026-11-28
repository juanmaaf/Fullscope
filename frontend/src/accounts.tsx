import { useCallback, useEffect, useState, type FormEvent } from "react";
import { attempt, post, send, unreachable } from "./api";
import { Balances } from "./balances";

// Accounts API (backend/fullscope/accounts/routes.py). The type decides the kind.
type Kind = "asset" | "liability";
type Account = { id: number; name: string; type: string; kind: Kind; currency: string };

const types: Record<Kind, Record<string, string>> = {
  asset: {
    cash: "Cash",
    investment: "Investment",
    property: "Property",
    pension: "Pension",
    other_asset: "Other asset",
  },
  liability: {
    loan: "Loan",
    mortgage: "Mortgage",
    credit_card: "Credit card",
    other_liability: "Other liability",
  },
};

const sections: [Kind, string][] = [
  ["asset", "Assets"],
  ["liability", "Liabilities"],
];

function TypeSelect({ value }: { value?: string }) {
  return (
    <select name="type" defaultValue={value} required className="rounded border px-2 py-1">
      {sections.map(([kind, title]) => (
        <optgroup key={kind} label={title}>
          {Object.entries(types[kind]).map(([type, label]) => (
            <option key={type} value={type}>
              {label}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

function formData(event: FormEvent<HTMLFormElement>): Record<string, FormDataEntryValue> {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget));
}

type RowProps = {
  account: Account;
  onChange: (request: Promise<Response>) => Promise<boolean>;
  onOpen: () => void;
};

function AccountRow({ account, onChange, onOpen }: RowProps) {
  const [editing, setEditing] = useState(false);
  const path = `/api/accounts/${account.id}`;

  async function save(event: FormEvent<HTMLFormElement>) {
    if (await onChange(send("PATCH", path, formData(event)))) setEditing(false);
  }

  function remove() {
    if (window.confirm(`Delete "${account.name}" and all its balances?`)) onChange(send("DELETE", path));
  }

  if (editing) {
    return (
      <li>
        <form onSubmit={save} className="flex gap-2">
          <input name="name" aria-label="Name" defaultValue={account.name} required className="rounded border px-2 py-1" />
          <TypeSelect value={account.type} />
          <button type="submit">Save</button>
          <button type="button" onClick={() => setEditing(false)}>
            Cancel
          </button>
        </form>
      </li>
    );
  }
  return (
    <li className="flex gap-2">
      <button onClick={onOpen} className="grow text-left underline">
        {account.name} · {types[account.kind][account.type]} · {account.currency}
      </button>
      <button onClick={() => setEditing(true)}>Edit</button>
      <button onClick={remove}>Delete</button>
    </li>
  );
}

export function Accounts() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const open = accounts.find((account) => account.id === openId);

  const load = useCallback(() => {
    fetch("/api/accounts")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then(setAccounts)
      .catch(() => setError(unreachable));
  }, []);

  useEffect(load, [load]);

  // Runs a change, then reloads the list or shows why it failed.
  async function change(request: Promise<Response>): Promise<boolean> {
    const message = await attempt(request);
    setError(message);
    if (!message) load();
    return !message;
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    const form = event.currentTarget;
    if (await change(post("/api/accounts", formData(event)))) form.reset();
  }

  return (
    <section className="mt-6 flex flex-col gap-4">
      {sections.map(([kind, title]) => (
        <div key={kind}>
          <h2 className="text-xl font-semibold">{title}</h2>
          <ul>
            {accounts
              .filter((account) => account.kind === kind)
              .map((account) => (
                <AccountRow
                  key={account.id}
                  account={account}
                  onChange={change}
                  onOpen={() => setOpenId(account.id)}
                />
              ))}
          </ul>
        </div>
      ))}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      <form onSubmit={add} className="flex gap-2">
        <input name="name" aria-label="New account name" placeholder="Name" required className="rounded border px-2 py-1" />
        <TypeSelect />
        <input
          name="currency"
          aria-label="Currency"
          placeholder="EUR"
          required
          maxLength={3}
          className="w-20 rounded border px-2 py-1"
        />
        <button type="submit" className="rounded bg-black px-3 py-1 text-white">
          Add account
        </button>
      </form>
      {open && <Balances key={open.id} account={open} />}
    </section>
  );
}
