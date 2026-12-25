import { describe, expect, it } from "vitest";
import { appNameProblem, emailProblem, textProblem } from "./boxChecks";

const INVISIBLE = "can't contain invisible characters";

describe("invisible characters", () => {
  it.each([
    ["a zero-width space", "Sur\u200bvey"],
    ["a tab", "Survey\tchat"],
    ["a no-break space", "Survey\u00a0chat"],
    // The gateway refuses the joiner inside it too.
    ["a family emoji", "Team \u{1F468}\u200D\u{1F469}"],
  ])("are refused in a name, an app's name and an email: %s", (_, typed) => {
    expect(textProblem(typed)).toBe(INVISIBLE);
    expect(appNameProblem(typed)).toBe(INVISIBLE);
    expect(emailProblem(`${typed}@example.test`)).toBe(INVISIBLE);
  });

  it.each(["Survey chat", "Éva", "Team \u{1F680}", " Sam\t"])("aren't seen in %j", (typed) => {
    expect(textProblem(typed)).toBeUndefined();
  });

  it("are said before an app's name is found to have no letter or number, as the gateway does", () => {
    expect(appNameProblem("!\u200b!")).toBe(INVISIBLE);
  });
});
