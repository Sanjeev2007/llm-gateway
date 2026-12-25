import { describe, expect, it } from "vitest";
import { formatCost, formatMoney } from "./formatMoney";

describe("Money", () => {
  it.each([
    ["50.00", "$50.00"],
    ["22.1500437", "$22.15"],
    ["0", "$0.00"],
    ["0.01", "$0.01"],
    ["0.0012", "$0.0012"],
    ["0.0000001", "<$0.0001"],
    ["1.005", "$1.01"], // half a cent goes up
    ["0.00999", "$0.0100"],
    ["1234567.5", "$1,234,567.50"],
  ])("shows a budget's %s as %s", (amount, shown) => {
    expect(formatMoney(amount)).toBe(shown);
  });

  it.each([
    ["0.1562", "$0.1562"],
    ["1.5", "$1.5000"],
    ["0.0001", "$0.0001"],
    ["0.00009", "<$0.0001"],
    ["0.00", "$0.0000"],
    ["0.07095", "$0.0710"],
    ["0.02125", "$0.0213"],
  ])("shows a cost of %s as %s", (amount, shown) => {
    expect(formatCost(amount)).toBe(shown);
  });
});
