import { OverlayHost } from "@ui-sdk/react/overlays";
import { useEffect, useRef, useState } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router";
import { GatewayError, logOut, onLoginEnded, whoAmI, type Me } from "./api";
import ForgotPassword from "./pages/ForgotPassword";
import Login from "./pages/Login";
import NewPassword from "./pages/NewPassword";
import SignUp from "./pages/SignUp";
import TestPage from "./pages/TestPage";
import Waiting from "./pages/Waiting";
import { AuthCard } from "./shared/AuthCard";
import { closeConfirmBox } from "./shared/ConfirmBox";
import { LoopLight } from "./shared/LoopLight";
import { popUpRefusal } from "./shared/PopUp";
import { Unreachable } from "./shared/Unreachable";
import Shell from "./Shell";

const CHECK_APPROVAL_EVERY_MS = 3000;

// Which screen shows. "in" means logged in, which includes people still waiting for approval.
type Screen =
  | { kind: "loading" }
  | { kind: "unreachable" }
  | { kind: "out"; message?: string }
  // `unreachable`: a page change couldn't ask the gateway, so the error shows in place of the page.
  | { kind: "in"; me: Me; unreachable?: boolean };

// Login, saying why when the gateway ended the login.
function loggedOutScreen(refusal: GatewayError): Screen {
  return { kind: "out", message: refusal.type === "logged_out" ? refusal.message : undefined };
}

async function askWhoAmI(): Promise<Screen> {
  try {
    return { kind: "in", me: await whoAmI() };
  } catch (refusal) {
    if (!(refusal instanceof GatewayError) || refusal.type === "unreachable") {
      return { kind: "unreachable" };
    }
    return loggedOutScreen(refusal);
  }
}

// Calls `run` on every navigation after the one it appeared on.
function OnPageChange({ run }: { run: () => void }) {
  const { key } = useLocation();
  const seen = useRef(key);

  useEffect(() => {
    if (seen.current !== key) {
      seen.current = key;
      run();
    }
  }, [key]);

  return null;
}

function Dashboard() {
  const [screen, setScreen] = useState<Screen>({ kind: "loading" });
  const navigate = useNavigate();
  const waiting = screen.kind === "in" && screen.me.status !== "approved";
  // Pages can be clicked faster than the gateway answers, so only the newest question's answer counts.
  const newest = useRef(0);

  // Someone who turns out to be logged out always sees Login first, whatever the address was.
  function show(next: Screen) {
    if (next.kind === "out") {
      navigate("/", { replace: true });
    }
    setScreen(next);
  }

  async function check() {
    const mine = ++newest.current;
    const next = await askWhoAmI();
    if (mine !== newest.current) {
      return;
    }
    if (next.kind === "unreachable") {
      // Inside the dashboard the frame stays around the error.
      setScreen((shown) => (shown.kind === "in" ? { ...shown, unreachable: true } : next));
    } else {
      show(next);
    }
  }

  // Any other call made while logged in can find the login ended too.
  useEffect(() => {
    if (screen.kind !== "in") {
      return;
    }
    onLoginEnded((refusal) => {
      newest.current += 1;
      show(loggedOutScreen(refusal));
    });
    return () => onLoginEnded(undefined);
  }, [screen.kind]);

  useEffect(() => {
    if (screen.kind === "loading") {
      check();
    }
  }, [screen.kind]);

  // The next check is only booked once the last one has answered, so they never overlap.
  useEffect(() => {
    if (!waiting) {
      return;
    }
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    function checkLater() {
      timer = setTimeout(async () => {
        const next = await askWhoAmI();
        if (stopped) {
          return;
        }
        if (next.kind !== "unreachable") {
          show(next);
        }
        checkLater();
      }, CHECK_APPROVAL_EVERY_MS);
    }
    checkLater();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [waiting]);

  function signedIn() {
    navigate("/", { replace: true });
    setScreen({ kind: "loading" });
  }

  async function onLogOut() {
    await logOut();
    newest.current += 1; // an answer still on its way mustn't bring the dashboard back
    navigate("/", { replace: true });
    setScreen({ kind: "out" });
  }

  // The sidebar has no place for an error, so it's said in a pop-up.
  async function logOutFromSidebar() {
    try {
      await onLogOut();
    } catch (refusal) {
      popUpRefusal(refusal);
    }
  }

  switch (screen.kind) {
    case "loading":
      return (
        <AuthCard>
          <p className="auth-note">Loading…</p>
        </AuthCard>
      );
    case "unreachable":
      return (
        <main className="opening">
          <Unreachable onTryAgain={() => setScreen({ kind: "loading" })} />
        </main>
      );
    case "out":
      return (
        <Routes>
          <Route path="/signup" element={<SignUp onSignedIn={signedIn} />} />
          <Route path="*" element={<Login message={screen.message} onSignedIn={signedIn} />} />
        </Routes>
      );
    case "in":
      if (waiting) {
        return <Waiting username={screen.me.username} onLogOut={onLogOut} />;
      }
      return (
        <>
          <OnPageChange run={check} />
          <Shell me={screen.me} onLogOut={logOutFromSidebar} tryAgain={screen.unreachable ? check : undefined} />
        </>
      );
  }
}

// Where pop-up messages and the "Are you sure?" box show. The box asks about the page it was opened on, so it closes
// when that's left: by a new alert's link, which can be clicked beside it, or because the login ended.
function Overlays() {
  const { key } = useLocation();

  useEffect(() => {
    closeConfirmBox();
  }, [key]);

  return <OverlayHost />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {import.meta.env.DEV && <Route path="/test-page" element={<TestPage />} />}
        {/* Outside the dashboard, so that they work for anyone, also while someone else is logged in here. */}
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/new-password" element={<NewPassword />} />
        <Route path="*" element={<Dashboard />} />
      </Routes>
      <Overlays />
      <LoopLight />
    </BrowserRouter>
  );
}
