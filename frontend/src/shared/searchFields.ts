/** A search's fields, by name. False: the search takes it, but it isn't shown as a field there.
    All names the gateway takes have to be in here, or a word after one could be read another way than there. */
export type SearchFields = Record<string, boolean>;

/** The apps' list and the Live map's box (app_list.py). Keys are only looked through by the list, for an admin. */
export const APP_FIELDS: SearchFields = {
  Name: true,
  Email: true,
  Developer: true,
  People: true,
  Status: true,
  Key: false,
};
export const APP_AND_KEY_FIELDS: SearchFields = { ...APP_FIELDS, Key: true };

/** The People list (people.py). */
export const PEOPLE_FIELDS: SearchFields = { Name: true, Email: true, Role: true, Status: true };

/** The Requests page's box (request_queries.py). */
export const REQUEST_FIELDS: SearchFields = { App: true, Developer: true, Provider: true };

/**
 * Where the search has a field's word, and how that word is written. The word ends behind `at`, before its colon.
 * The same rule as the gateway's field_conditions (core/search.py): a field starts a word, capitals don't count,
 * and a word inside a quoted value isn't a field.
 */
export function fieldWords(search: string, fields: SearchFields) {
  const names = Object.keys(fields);
  const any = names.join("|");
  const field = new RegExp(`(?<!\\S)(${any}):\\s*(?:"[^"]*"?|(?!(?:${any}):)\\S*)\\s*`, "gi");
  return Array.from(search.matchAll(field), ({ index, 1: typed }) => {
    const word = names.find((name) => name.toLowerCase() === typed.toLowerCase())!;
    return { at: index, word };
  }).filter(({ word }) => fields[word]);
}

/** The search with each field's word written as it should be. It's as long as before. */
export function withFieldWords(search: string, fields: SearchFields) {
  return fieldWords(search, fields).reduce(
    (text, { at, word }) => text.slice(0, at) + word + text.slice(at + word.length),
    search
  );
}
