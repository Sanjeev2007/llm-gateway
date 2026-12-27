import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import type { Me } from "./api";
import Icon from "./Icon";
import AppPage from "./pages/AppPage";
import AppsPage from "./pages/AppsPage";
import AuditPage from "./pages/AuditPage";
import LiveMapPage from "./pages/LiveMapPage";
import PeoplePage from "./pages/PeoplePage";
import PersonPage from "./pages/PersonPage";
import ProvidersPage from "./pages/ProvidersPage";
import RequestPage from "./pages/RequestPage";
import RequestsPage from "./pages/RequestsPage";
import UsagePage from "./pages/UsagePage";
import { Logo } from "./shared/Logo";
import { NotificationCenter, type AlertsNow } from "./shared/NotificationCenter";
import { AdminRoutes } from "./shared/OnlyAdmins";
import { CRUMB_END, PAGE_SIDE, PAGE_TITLE } from "./shared/PageHead";
import { ROLE_WORDS } from "./shared/roles";
import { Unreachable } from "./shared/Unreachable";
import { Keeper } from "./shared/useKept";
import { useWaitingCount } from "./shared/useWaitingCount";
import "./shared/tables.css"; // the count's look
import "./Shell.css";
import ThemeSwitch from "./ThemeSwitch";

const PAGES = [
  {
    path: "",
    name: "Live map",
    icon: (
      <>
        <path d="m10.586 5.414-5.172 5.172M18.586 13.414l-5.172 5.172M6 12h12" />
        <circle cx="12" cy="20" r="2" />
        <circle cx="12" cy="4" r="2" />
        <circle cx="20" cy="12" r="2" />
        <circle cx="4" cy="12" r="2" />
      </>
    ),
  },
  {
    path: "usage",
    name: "Usage",
    icon: <path d="M3 3v16a2 2 0 0 0 2 2h16M18 17V9M13 17V5M8 17v-3" />,
  },
  {
    path: "requests",
    name: "Requests",
    icon: <path d="M3 5h.01M3 12h.01M3 19h.01M8 5h13M8 12h13M8 19h13" />,
  },
  {
    path: "apps",
    name: "Apps",
    icon: (
      <>
        <rect width="7" height="7" x="3" y="3" rx="1" />
        <rect width="7" height="7" x="14" y="3" rx="1" />
        <rect width="7" height="7" x="14" y="14" rx="1" />
        <rect width="7" height="7" x="3" y="14" rx="1" />
      </>
    ),
  },
  {
    path: "providers",
    name: "Providers",
    icon: (
      <>
        <path d="M10 12h4M10 8h4M14 21v-3a2 2 0 0 0-4 0v3" />
        <path d="M6 10H4a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-2" />
        <path d="M6 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16" />
      </>
    ),
  },
  {
    path: "people",
    name: "People",
    adminsOnly: true,
    icon: (
      <>
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M16 3.128a4 4 0 0 1 0 7.744" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
        <circle cx="9" cy="7" r="4" />
      </>
    ),
  },
  {
    path: "audit",
    name: "Audit",
    adminsOnly: true,
    icon: (
      <>
        <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
        <path d="m9 12 2 2 4-4" />
      </>
    ),
  },
];

interface ShellProps {
  me: Me;
  onLogOut: () => void | Promise<void>;
  // Given when the gateway couldn't be reached: the error shows in place of the page.
  tryAgain?: () => Promise<void>;
}

// The dashboard around every page: the sidebar, the "where you are" line, and the page itself.
export default function Shell({ me, onLogOut, tryAgain }: ShellProps) {
  // In small letters, because the routes don't mind capitals either. `inner`: one thing of a list is open.
  const { pathname, key } = useLocation();
  const [, section, inner] = pathname.toLowerCase().split("/");
  const [loadedAt] = useState(key);
  const list = PAGES.find((page) => page.path === section)?.name;
  const shown = me.role === "admin" ? PAGES : PAGES.filter((page) => !page.adminsOnly);
  const inMenu = shown.some((page) => page.path === section);
  const waiting = useWaitingCount(me.role === "admin");
  const [alerts, setAlerts] = useState<AlertsNow>();
  const [bellOpen, setBellOpen] = useState(false);

  return (
    <div className="app">
      <aside>
        <div className="brand">
          <Logo />
          <div>
            <b>LLM Gateway</b>
            <span>{me.company_name}</span>
          </div>
          {/* By name, like the pages: after a login in another tab, the other person's alerts aren't "new". */}
          <NotificationCenter
            key={me.username}
            alerts={alerts}
            onHeard={setAlerts}
            open={bellOpen}
            onOpenChange={setBellOpen}
          />
        </div>
        <nav aria-label="Pages">
          {shown.map((page) => (
            <NavLink key={page.path} to={`/${page.path}`}>
              <Icon>{page.icon}</Icon>
              {page.name}
              {page.path === "people" && waiting > 0 && (
                <>
                  <span className="count" aria-hidden="true">
                    {waiting}
                  </span>
                  <span data-slot="visually-hidden">, {waiting} waiting for approval</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="side-foot">
          <div className="who">
            <div className="avatar" aria-hidden="true">
              {me.username.slice(0, 2).toUpperCase()}
            </div>
            <div>
              <div>{me.username}</div>
              <div className="role">{ROLE_WORDS[me.role]}</div>
            </div>
          </div>
          <ThemeSwitch />
          <Button className="side-btn" onClick={onLogOut}>
            <Icon>
              <path d="m16 17 5-5-5-5M21 12H9M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
            </Icon>
            Log out
          </Button>
        </div>
      </aside>
      <main>
        {/* One line: where you are, then what the page puts there (PageHead.tsx). */}
        <div className="topbar">
          <nav aria-label="Where you are">
            {inMenu && inner && <Link to={`/${section}`}>{list}</Link>}
            {/* A list's page says its name with its title. The error and "Only admins" boxes have none there. */}
            {(!inMenu || (tryAgain && !inner)) && <span className="here">{list}</span>}
            <span id={CRUMB_END} />
          </nav>
          <div id={PAGE_TITLE} />
          <div id={PAGE_SIDE} />
        </div>
        <div className="content">
          {/* By name, so that nobody gets what another person searched, also after a change of login in another tab. */}
          <Keeper key={me.username} loadedAt={loadedAt}>
            {tryAgain ? (
              <Unreachable onTryAgain={tryAgain} />
            ) : (
              <Routes>
                <Route
                  index
                  element={<LiveMapPage role={me.role} alerts={alerts} onOpenAlerts={() => setBellOpen(true)} />}
                />
                <Route path="usage" element={<UsagePage />} />
                <Route path="requests" element={<RequestsPage />} />
                <Route path="requests/:requestId" element={<RequestPage role={me.role} />} />
                <Route path="apps" element={<AppsPage role={me.role} />} />
                <Route path="apps/:appId" element={<AppPage role={me.role} />} />
                <Route path="providers" element={<ProvidersPage role={me.role} />} />
                <Route path="people" element={<AdminRoutes role={me.role} what="people" />}>
                  <Route index element={<PeoplePage />} />
                  <Route path="person" element={<PersonPage />} />
                </Route>
                <Route path="audit" element={<AdminRoutes role={me.role} what="the audit" />}>
                  <Route index element={<AuditPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            )}
          </Keeper>
        </div>
      </main>
    </div>
  );
}
