import { Switch, SwitchThumb } from "@ui-sdk/react/switch";
import { useState } from "react";

// As in the v5 prototype: the browser keeps the choice, and dark unless light was chosen.
const SAVED = "gw-dark";

function showTheme(dark: boolean) {
  document.documentElement.classList.toggle("dark", dark);
}

// Runs on import, so a saved light theme is there before anything is drawn.
showTheme(localStorage.getItem(SAVED) !== "0");

export default function ThemeSwitch() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  function choose(next: boolean) {
    showTheme(next);
    localStorage.setItem(SAVED, next ? "1" : "0");
    setDark(next);
  }

  return (
    <label className="theme-switch">
      Dark theme
      <Switch checked={dark} onCheckedChange={choose}>
        <SwitchThumb />
      </Switch>
    </label>
  );
}
