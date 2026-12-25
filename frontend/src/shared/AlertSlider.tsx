import { Slider, SliderControl, SliderIndicator, SliderThumb, SliderTrack } from "@ui-sdk/react/slider";
import type { Provider } from "../api";
import { amountProblem } from "./boxChecks";
import { formatMoney } from "./formatMoney";
import { PROVIDER_LABELS } from "./providers";
import { toned } from "./metal/tones";
import "./AlertSlider.css";

// The dollars written in a box, as whole cents, so that no sum is off by a float's error. Null when it's no amount.
function toCents(typed: string) {
  const [, dollars, cents = ""] = /^(\d+)(?:\.(\d{0,2}))?$/.exec(typed.trim()) ?? [];
  return dollars === undefined ? null : Number(dollars) * 100 + Number(cents.padEnd(2, "0"));
}

interface AlertSliderProps {
  monthly: string; // as typed in its box
  alert: string; // as typed in its box. Empty: no alert
  provider: Provider;
  // What the alert's box then says.
  onChange: (alert: string) => void;
}

// Sets the alert's dollar amount as a part of the monthly amount. The box stays what counts: a typed amount
// only moves the slider, and one above the monthly amount leaves it at its right end.
export default function AlertSlider({ provider, monthly, alert, onChange }: AlertSliderProps) {
  const month = amountProblem(monthly.trim()) ? null : toCents(monthly);
  const cents = toCents(alert);
  const percent = month && cents !== null ? (cents * 100) / month : null;
  const amount = cents === null ? alert.trim() : formatMoney(alert.trim());
  const share = percent === null ? "" : `${Math.round(percent)}% of the monthly amount`;

  return (
    <div className="alert-slider">
      <Slider<number>
        // Whole, as its steps are: from a part like 0.92%, a step can round to the same cents and never leave.
        value={Math.min(Math.round(percent ?? 0), 100)}
        disabled={!month}
        thumbAlignment="edge"
        // What a screen reader says for the thumb, in place of the number.
        format={() => (amount ? [amount, share].filter(Boolean).join(", ") : "No alert")}
        onValueChange={(part) => onChange(part ? (Math.round((month! * part) / 100) / 100).toFixed(2) : "")}
      >
        <SliderControl>
          <SliderTrack>
            <SliderIndicator className="toned" style={toned("a2")} />
            <SliderThumb aria-label={`${PROVIDER_LABELS[provider]} alert, part of the monthly amount`} />
          </SliderTrack>
        </SliderControl>
      </Slider>
      <div className="ends">
        <span>No alert</span>
        <span>{share && `${amount} · ${share}`}</span>
        <span>{month !== null && formatMoney(monthly.trim())}</span>
      </div>
    </div>
  );
}
