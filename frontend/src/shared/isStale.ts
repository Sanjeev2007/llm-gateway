import { GatewayError } from "../api";

// Refusals that mean what's on screen is old: what it shows changed meanwhile, or the admin's own role did.
const STALE: GatewayError["type"][] = ["out_of_date", "not_found", "not_allowed"];

export const isStale = (refusal: unknown) => refusal instanceof GatewayError && STALE.includes(refusal.type);
