// Money comes from the gateway as a text with every decimal. It's only rounded here, to be shown.

/** Four decimals, for what a request cost. "—" when the cost isn't known. */
export function formatCost(amount: string | null) {
  if (amount === null) return "—";
  const dollars = Number(amount);
  return dollars > 0 && dollars < 0.0001 ? "<$0.0001" : `$${dollars.toFixed(4)}`;
}

/** Two decimals, for budgets and spending. Under a cent it's four, or it would look like nothing. */
export function formatMoney(amount: string) {
  const dollars = Number(amount);
  return dollars > 0 && dollars < 0.01 ? formatCost(amount) : `$${dollars.toFixed(2)}`;
}
