// The test browser lays nothing out, so these only keep the rules that make the pages fit 1105px wide.
/// <reference types="node" />
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// Read as a file: an imported stylesheet is empty in the tests.
const appPage = readFileSync("src/pages/AppPage.css", "utf8");
const tables = readFileSync("src/shared/tables.css", "utf8");
const appsPage = readFileSync("src/pages/AppsPage.css", "utf8");
const requestsPage = readFileSync("src/pages/RequestsPage.css", "utf8");

describe("what fits on a narrow screen", () => {
  it("cuts a cancelled key's name only when it's wider than its column", () => {
    expect(appPage).toMatch(/\.frow \.tbl \{[^}]*& :is\(th, td\) \{[^}]*overflow-wrap: break-word;/);
  });

  it("takes room out of the cells of the requests list, so that the time stays in view", () => {
    expect(tables).toMatch(/max-width: 1200px[^@]*\.requests\) [^@]*padding-inline: 10px;/);
  });

  it("gives an app's name room to tell apps apart that start the same", () => {
    expect(appsPage).toMatch(/max-width: min\(320px, 20vw\);/);
    expect(tables).toMatch(/max-width: 1200px[^@]*:is\(\.apps, [^@]*padding-inline: 10px;/);
  });

  it("makes a refusal reason's column as wide as the reason, so that it stays out of the next one", () => {
    expect(requestsPage).toMatch(/\.why \{[^}]*width: max-content;\s*max-width: clamp\(110px,/);
  });
});
