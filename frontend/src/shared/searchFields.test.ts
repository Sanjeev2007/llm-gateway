import { describe, expect, it } from "vitest";
import { APP_AND_KEY_FIELDS, APP_FIELDS, fieldWords, REQUEST_FIELDS, withFieldWords, type SearchFields } from "./searchFields";

// The search with [ ] around what gets a box: a field's word and its colon.
function boxed(search: string, fields: SearchFields = { Name: true, Role: true }) {
  const text = withFieldWords(search, fields);
  return fieldWords(search, fields).reduceRight(
    (marked, { at, word }) => `${marked.slice(0, at)}[${word}:]${marked.slice(at + word.length + 1)}`,
    text
  );
}

describe("the field words of a search", () => {
  // The same cases as the gateway's test of field_conditions (backend/tests/test_search.py).
  it.each([
    ["", ""],
    ["raj  iyer", "raj  iyer"],
    ["role:admin", "[Role:]admin"],
    ["ROLE:Admin", "[Role:]Admin"],
    ["role: admin", "[Role:] admin"],
    ["role:admin name:raj", "[Role:]admin [Name:]raj"],
    ["role:admin role:viewer", "[Role:]admin [Role:]viewer"],
    ["role:admin raj iyer", "[Role:]admin raj iyer"],
    ["raj role:admin iyer", "raj [Role:]admin iyer"],
    ['name:"raj iyer"', '[Name:]"raj iyer"'],
    ['name: "raj iyer" sam', '[Name:] "raj iyer" sam'],
    ['name:"raj iyer', '[Name:]"raj iyer'],
    ['name:""', '[Name:]""'],
    ["role:", "[Role:]"],
    ["role: role:", "[Role:] [Role:]"],
    ["role: name:raj", "[Role:] [Name:]raj"],
    ["team:red", "team:red"],
    ["myrole:admin", "myrole:admin"],
    ['"raj iyer"', '"raj iyer"'],
    // And a word inside a quoted value, which isn't a field.
    ['name:"a role:x" role:admin', '[Name:]"a role:x" [Role:]admin'],
    ['name:"a"role:x', '[Name:]"a"role:x'],
  ])("reads %j as the gateway does", (search, marked) => {
    expect(boxed(search)).toBe(marked);
  });

  it("knows provider: on the Requests page", () => {
    expect(boxed("provider:openai app:x", REQUEST_FIELDS)).toBe("[Provider:]openai [App:]x");
    expect(boxed('PROVIDER:"northwind ai"', REQUEST_FIELDS)).toBe('[Provider:]"northwind ai"');
  });

  it("shows key: only where keys can be searched, and still knows its quoted value", () => {
    expect(boxed("key:8f3k", APP_AND_KEY_FIELDS)).toBe("[Key:]8f3k");
    expect(boxed("key:8f3k", APP_FIELDS)).toBe("key:8f3k");
    expect(boxed('key:"a name:x"', APP_FIELDS)).toBe('key:"a name:x"');
  });
});
