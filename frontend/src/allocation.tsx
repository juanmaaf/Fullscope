import { useTranslation } from "react-i18next";
import { typeLabel } from "./accounts";
import { formatAmount, formatPercent } from "./format";

// Allocation API (backend/fullscope/networth/routes.py): the same values as net worth, by type.
// accounts: the names summed; null is money in transit (#138).
type Group = { type: string; value: string; share: string | null; accounts: (string | null)[] };
export type Allocation = { date: string; currency: string; incomplete: string[]; assets: Group[]; liabilities: Group[] };


export function Allocation({ allocation }: { allocation: Allocation }) {
  const { t } = useTranslation();
  return (
    <section className="flex min-w-0 flex-col gap-6">
      <h2 className="text-lg font-semibold">{t("allocation.title")}</h2>
      <Side title={t("common.assets")} groups={allocation.assets} currency={allocation.currency} kind="asset" />
      <Side title={t("common.liabilities")} groups={allocation.liabilities} currency={allocation.currency} kind="liability" />
    </section>
  );
}

type SideProps = { title: string; groups: Group[]; currency: string; kind: "asset" | "liability" };

function Side({ title, groups, currency, kind }: SideProps) {
  const { t } = useTranslation();
  if (groups.length === 0) return null;
  // Assets in ink, liabilities in their own colour; every row also has its label (docs/design/design.md).
  const bar = kind === "liability" ? "bg-liability" : "bg-text";
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">{title}</h3>
      <ul aria-label={title} className="flex flex-col gap-4">
        {groups.map((group) => (
          <li key={group.type} className="flex flex-col gap-1">
            <div className="flex items-baseline gap-3">
              <span className="min-w-0 grow">{typeLabel(group.type)}</span>
              <span className="whitespace-nowrap">{formatAmount(group.value, currency)}</span>
              {/* Fixed width, so shares line up and never wrap. */}
              <span className="w-16 shrink-0 text-right whitespace-nowrap text-muted">{group.share !== null && formatPercent(group.share)}</span>
            </div>
            {/* The share only sizes the bar; the text above shows the API's figures. */}
            <div aria-hidden="true" className="h-2 rounded-full bg-track">
              <div className={`h-2 rounded-full ${bar}`} style={{ width: `${Math.min(100, Math.max(0, Number(group.share ?? 0)))}%` }} />
            </div>
            <p className="text-sm text-muted">{group.accounts.map((name) => name ?? t("systemNames.572_TR")).join(", ")}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
