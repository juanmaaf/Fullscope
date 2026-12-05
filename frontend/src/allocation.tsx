import { useTranslation } from "react-i18next";
import { typeLabel } from "./accounts";
import { formatAmount, formatPercent } from "./format";

// Allocation API (backend/fullscope/networth/routes.py): the same values as net worth, by type.
type Group = { type: string; value: string; share: string | null; accounts: string[] };
export type Allocation = { date: string; currency: string; incomplete: string[]; assets: Group[]; liabilities: Group[] };


export function Allocation({ allocation }: { allocation: Allocation }) {
  const { t } = useTranslation();
  return (
    <section className="flex min-w-0 flex-col gap-2">
      <h2 className="text-lg font-semibold">{t("allocation.title")}</h2>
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
            {/* The label gives way first on narrow screens; the full account list is in `title`. */}
            <span className="w-28 min-w-0 shrink" title={group.accounts.join(", ")}>
              <span className="block truncate">{typeLabel(group.type)}</span>
              <span className="block truncate text-xs">{group.accounts.join(", ")}</span>
            </span>
            <span className="h-3 min-w-12 grow bg-track">
              {/* The share only sizes the bar; the text shows the API's figures. */}
              <span className="block h-3 bg-accent" style={{ width: `${Math.min(100, Math.max(0, Number(group.share ?? 0)))}%` }} />
            </span>
            <span className="shrink-0 text-right whitespace-nowrap tabular-nums">
              {formatAmount(group.value, currency)}
              {group.share !== null && ` · ${formatPercent(group.share)}`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
