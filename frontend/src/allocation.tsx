import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { typeLabel } from "./accounts";
import { today, unreachable } from "./api";
import { formatAmount, formatPercent } from "./format";

// Allocation API (backend/fullscope/networth/routes.py): the same values as net worth, by type.
type Group = { type: string; value: string; share: string | null; accounts: string[] };
type Allocation = { date: string; currency: string; incomplete: string[]; assets: Group[]; liabilities: Group[] };


export function Allocation() {
  const { t } = useTranslation();
  const [allocation, setAllocation] = useState<Allocation | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`/api/allocation?on=${today()}`)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then(setAllocation)
      .catch(() => setError(unreachable()));
  }, []);

  if (error) return <p className="mt-6">{error}</p>;
  if (!allocation) return null;
  const empty = allocation.assets.length === 0 && allocation.liabilities.length === 0;
  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">{t("allocation.title")}</h2>
      {empty && <p>{t("common.noBalances")}</p>}
      <Side title={t("common.assets")} groups={allocation.assets} currency={allocation.currency} />
      <Side title={t("common.liabilities")} groups={allocation.liabilities} currency={allocation.currency} />
    </section>
  );
}

function Side({ title, groups, currency }: { title: string; groups: Group[]; currency: string }) {
  if (groups.length === 0) return null;
  return (
    <div>
      <h3 className="font-semibold">{title}</h3>
      <ul aria-label={title}>
        {groups.map((group) => (
          <li key={group.type} className="flex items-center gap-2">
            <span className="w-32" title={group.accounts.join(", ")}>
              {typeLabel(group.type)}
              <span className="block text-xs">{group.accounts.join(", ")}</span>
            </span>
            <span className="h-3 grow bg-track">
              {/* The share only sizes the bar; the text shows the API's figures. */}
              <span className="block h-3 bg-accent" style={{ width: `${Math.min(100, Math.max(0, Number(group.share ?? 0)))}%` }} />
            </span>
            <span className="w-40 text-right tabular-nums">
              {formatAmount(group.value, currency)}
              {group.share !== null && ` · ${formatPercent(group.share)}`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
