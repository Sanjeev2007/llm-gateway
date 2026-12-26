import { Button } from "@ui-sdk/react/button";
import type { ComponentProps } from "react";
import { useNavigate } from "react-router";
import { logOut } from "../api";
import { useGatewayAction } from "./AuthCard";
import { ErrorMessage } from "./ErrorMessage";

// Leads to Login from a page outside the dashboard. Someone else can be logged in on this browser, and then their
// dashboard would open instead. So it logs them out first.
export function LogInButton(look: Pick<ComponentProps<typeof Button>, "autoFocus"> & { "data-variant"?: "solid" }) {
  const { busy, error, run } = useGatewayAction();
  const navigate = useNavigate();

  return (
    <>
      {error && <ErrorMessage>{error}</ErrorMessage>}
      <Button {...look} disabled={busy} onClick={() => run(logOut, () => navigate("/"))}>
        Log in
      </Button>
    </>
  );
}
