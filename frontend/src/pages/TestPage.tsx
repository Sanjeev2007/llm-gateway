// A page that only exists in development (see App.tsx), for trying shared pieces by hand.
import { OverlayHost } from "@ui-sdk/react/overlays";
import { useState } from "react";
import { areYouSure } from "../shared/ConfirmBox";
import { popUp } from "../shared/PopUp";

export default function TestPage() {
  const [messages, setMessages] = useState(0);
  const [deleted, setDeleted] = useState(0);

  function showMessage() {
    popUp(`Message ${messages + 1}`);
    setMessages(messages + 1);
  }

  async function deleteSomething() {
    if (await areYouSure("Delete Survey chat?", "It can't be undone. Its key is cancelled.")) {
      setDeleted((count) => count + 1);
    }
  }

  return (
    <main>
      <button onClick={showMessage}>Show a message</button>
      <button onClick={deleteSomething}>Delete something</button>
      <p>Deleted {deleted} times</p>
      <OverlayHost />
    </main>
  );
}
