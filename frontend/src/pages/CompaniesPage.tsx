import { Button } from "@ui-sdk/react/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/react/select";
import { useState } from "react";
import {
  getCompanies,
  markCompanyDown,
  markCompanyUp,
  setFakeMode,
  type CompanyState,
  type FakeMode,
  type Me,
} from "../api";
import { areYouSure } from "../shared/ConfirmBox";
import { isStale } from "../shared/isStale";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { popUp, popUpRefusal } from "../shared/PopUp";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "../shared/tables.css";
import "./CompaniesPage.css";

const MODE_WORDS: Record<FakeMode, string> = {
  normal: "Normal",
  slow: "Slow",
  never_starts: "Never starts",
  stops_halfway: "Stops halfway",
  error: "Error",
  too_many_requests: "Too many requests",
  out_of_money: "Out of money",
  written_wrong: "Written wrong",
};
const MODES = Object.entries(MODE_WORDS).map(([value, label]) => ({ value: value as FakeMode, label }));

// The button that called this stays pending until the returned promise settles.
// It answers whether the call worked.
type Act = (call: () => Promise<unknown>, message: string) => Promise<boolean>;

export default function CompaniesPage({ role }: { role: Me["role"] }) {
  const [page, reload] = useLoad(getCompanies);
  const isAdmin = role === "admin";

  const act: Act = async (call, message) => {
    try {
      await call();
    } catch (refusal) {
      popUpRefusal(refusal);
      // Not after other refusals: an unreachable gateway would then take the whole page away.
      if (isStale(refusal)) {
        await reload();
      }
      return false;
    }
    popUp(message);
    await reload();
    return true;
  };

  const companies = page.state === "loaded" ? page.data.companies : [];
  const real = companies.filter((company) => company.mode === null);
  const fake = companies.find((company) => company.mode !== null);

  return (
    <>
      <PageHead
        title="Companies"
        description={
          isAdmin
            ? "Mark a company down to send every request to the backup. Changes go in the audit."
            : "Which AI companies are up or down, and the fake provider's mode."
        }
      />
      {page.state === "loading" && <LoadingCards count={2} />}
      {/* An answer with no company at all is no more use than no answer. */}
      {(page.state === "failed" || (page.state === "loaded" && companies.length === 0)) && (
        <Unreachable onTryAgain={reload} />
      )}
      <div className="companies">
        {real.length > 0 && <RealCompanies companies={real} isAdmin={isAdmin} act={act} />}
        {fake && <FakeProvider company={fake} isAdmin={isAdmin} act={act} />}
      </div>
    </>
  );
}

function RealCompanies({ companies, isAdmin, act }: { companies: CompanyState[]; isAdmin: boolean; act: Act }) {
  async function markDown({ name, label }: CompanyState) {
    const other = companies.find((company) => company.name !== name)!;
    const sure = await areYouSure(
      `Mark ${label} down?`,
      other.is_down
        ? `${other.label} is down too, so requests to both will be refused until you mark one up.`
        : `Requests to ${label} will go to ${other.label}, and be charged to that budget, until you mark it up.`
    );
    if (sure) {
      await act(() => markCompanyDown(name), `${label} marked down`);
    }
  }

  return (
    <section className="card">
      <div className="card-h">
        <h2>AI companies</h2>
      </div>
      <ul>
        {companies.map((company) => (
          <li key={company.name}>
            <span className="company-icon" data-company={company.name} aria-hidden="true">
              {company.label[0]}
            </span>
            <div>
              <b>{company.label}</b>{" "}
              <span className={`pill ${company.is_down ? "bad" : "ok"}`}>{company.is_down ? "down" : "up"}</span>
              <small>{company.models.join(", ")}</small>
            </div>
            {isAdmin &&
              (company.is_down ? (
                <Button
                  data-variant="solid"
                  onClick={() => act(() => markCompanyUp(company.name), `${company.label} marked up`)}
                >
                  Mark up
                </Button>
              ) : (
                <Button data-variant="destructive" onClick={() => markDown(company)}>
                  Mark down
                </Button>
              ))}
          </li>
        ))}
      </ul>
    </section>
  );
}

function FakeProvider({ company, isAdmin, act }: { company: CompanyState; isAdmin: boolean; act: Act }) {
  const saved = company.mode!;
  // Nothing picked yet, or the pick was saved: the list shows the gateway's mode.
  const [picked, setPicked] = useState<FakeMode>();
  const mode = picked ?? saved;

  async function save() {
    if (await act(() => setFakeMode(mode), "Mode saved · logged in the audit")) {
      // Another mode may have been picked while this one was being saved.
      setPicked((now) => (now === mode ? undefined : now));
    }
  }

  return (
    <section className="card">
      <div className="card-h">
        <h2>Fake provider</h2>
        <span className="pill">fake</span>
      </div>
      <div className="fake-row">
        <b>{company.label}</b>
        <div>
          {isAdmin ? (
            <Select<FakeMode> items={MODES} value={mode} onValueChange={(value) => value && setPicked(value)}>
              <SelectTrigger aria-label={`${company.label} mode`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MODES.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <span>{MODE_WORDS[saved]}</span>
          )}
          <small>
            Model <code>{company.models.join(", ")}</code>. For testing. Goes back to normal after a restart.
          </small>
        </div>
      </div>
      {isAdmin && (
        <div className="fake-foot">
          <Button data-variant="solid" disabled={mode === saved} onClick={save}>
            Save
          </Button>
        </div>
      )}
    </section>
  );
}
