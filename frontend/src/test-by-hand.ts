// Calls whose answers a test gives by hand, one per call, for hooks that load.
import { act } from "@testing-library/react";
import { GatewayError } from "./api";

export const unreachable = new GatewayError("unreachable", "Can't reach the gateway", 0);

export function answersByHand<Data>() {
  const calls: { answer: (data: Data) => Promise<void>; refuse: (error?: Error) => Promise<void> }[] = [];
  const load = () =>
    new Promise<Data>((resolve, reject) => {
      calls.push({
        answer: (data) => act(async () => resolve(data)),
        refuse: (error = unreachable) => act(async () => reject(error)),
      });
    });
  return { load, calls };
}
