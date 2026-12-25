import type { PriceList } from "../api";

// Money comes from the gateway as a text with every decimal. It's only rounded here, to be shown.

// The text itself is rounded: as a number, 0.07095 would be a hair under that and round down.
function rounded(amount: string, decimals: number) {
  const format = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
    useGrouping: false,
  });
  return `$${format.format(amount as Intl.StringNumericLiteral)}`;
}

/** Four decimals, for what a request cost. "—" when the cost isn't known. */
export function formatCost(amount: string | null) {
  if (amount === null) return "—";
  const dollars = Number(amount);
  return dollars > 0 && dollars < 0.0001 ? "<$0.0001" : rounded(amount, 4);
}

/** Two decimals, for budgets and spending. Under a cent it's four, or it would look like nothing. */
export function formatMoney(amount: string) {
  const dollars = Number(amount);
  return dollars > 0 && dollars < 0.01 ? formatCost(amount) : rounded(amount, 2);
}

/** The heading over costs, which says when they're at demo prices. */
export const costLabel = (priceList: PriceList) => (priceList === "demo" ? "Cost (demo)" : "Cost");
