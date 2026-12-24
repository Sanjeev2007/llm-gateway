// Task 125: a page's title, description, buttons and demo tag are drawn in the frame's one top line.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { CRUMB_END } from "./Crumb";
import { DemoTag } from "./DemoTag";
import PageHead, { PAGE_SIDE, PAGE_TITLE } from "./PageHead";

// The top line's three empty parts, as Shell.tsx has them.
function draw(page: React.ReactNode, address = "/apps") {
  render(
    <MemoryRouter initialEntries={[address]}>
      <span id={CRUMB_END} />
      <div id={PAGE_TITLE} />
      <div id={PAGE_SIDE} />
      <main>{page}</main>
    </MemoryRouter>
  );
  const part = (id: string) => document.getElementById(id)!;
  return { afterList: part(CRUMB_END), middle: part(PAGE_TITLE), side: part(PAGE_SIDE) };
}

describe("the page's head", () => {
  it("puts a list's title where you are, then its description, and its buttons and demo tag at the end", () => {
    const { afterList, middle, side } = draw(
      <>
        <DemoTag top />
        <PageHead title="Apps" description="Apps that call the AI.">
          <button>New app</button>
        </PageHead>
      </>
    );

    expect(afterList).toContainElement(screen.getByRole("heading", { level: 1, name: "Apps" }));
    expect(afterList).toHaveTextContent(/^Apps$/);
    expect(middle).toContainElement(screen.getByTitle("Apps that call the AI."));
    expect(side).toContainElement(screen.getByRole("button", { name: "New app" }));
    expect(side).toContainElement(screen.getByText("Demo prices"));
    expect(screen.getByRole("main")).toBeEmptyDOMElement();
  });

  it("puts one thing's name, with its pill, after its list", () => {
    const { afterList, middle } = draw(
      <PageHead inner title="Survey chat" mark={<span>Deleted</span>} description="Never used" />,
      "/apps/1"
    );

    expect(afterList).toHaveTextContent("/Survey chatDeleted");
    expect(afterList).toContainElement(screen.getByRole("heading", { level: 1 }));
    expect(screen.getByTitle("Survey chat")).toHaveTextContent("Survey chat");
    expect(middle).toHaveTextContent(/^Never used$/);
  });

  it("keeps the title that stands in on a thing's page out of where you are", () => {
    const { afterList, middle } = draw(<PageHead title="App" />, "/apps/1");

    expect(middle).toContainElement(screen.getByRole("heading", { level: 1, name: "App" }));
    expect(afterList).toBeEmptyDOMElement();
  });

  it("leaves a demo tag that isn't for the top line where it is", () => {
    const { side } = draw(<DemoTag />);

    expect(screen.getByRole("main")).toContainElement(screen.getByText("Demo prices"));
    expect(side).toBeEmptyDOMElement();
  });
});
