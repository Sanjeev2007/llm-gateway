// The test browser lays nothing out, so these only keep the rules that make the pages fit 1105px wide.
/// <reference types="node" />
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// Read as a file: an imported stylesheet is empty in the tests.
const appPage = readFileSync("src/pages/AppPage.css", "utf8");

describe("what fits on a narrow screen", () => {
  it("cuts a cancelled key's name only when it's wider than its column", () => {
    expect(appPage).toMatch(/\.frow \.tbl \{[^}]*& :is\(th, td\) \{[^}]*overflow-wrap: break-word;/);
  });
});
