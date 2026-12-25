import { useState } from "react";

/**
 * What a box or a list shows: the saved value until something is typed or picked. `forget` is for after saving
 * what was `sent`: it shows the saved value again, unless something else was typed or picked meanwhile.
 */
export function useDraft<Value>(saved: Value) {
  const [typed, setTyped] = useState<Value>();
  const forget = (sent: Value) => setTyped((now) => (now === sent ? undefined : now));
  return [typed ?? saved, setTyped, forget] as const;
}
