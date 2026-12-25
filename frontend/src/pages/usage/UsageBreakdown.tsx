// The usage by model, and why requests were refused or failed.
import type { UsageReason, UsageReport } from "../../api";
import { counted, formatCount } from "../../shared/formatCount";
import { costLabel } from "../../shared/formatMoney";
import { toned } from "../../shared/metal/tones";
import { PROVIDER_LABELS } from "../../shared/providers";
import { formatTook } from "../../shared/requestLooks";
import { NoneRow, TableBox } from "../../shared/TableBox";
import { LOOKS, costOf, formatUsageCost } from "./usageWords";

export default function UsageBreakdown({ report }: { report: UsageReport }) {
  return (
    <div className="usage-two wide">
      <ByModel report={report} />
      <Why reasons={report.reasons} unanswered={report.total.refused + report.total.failed} />
    </div>
  );
}

function ByModel({ report: { models, price_list } }: { report: UsageReport }) {
  return (
    <section className="card">
      <div className="card-h">
        <h2>By model</h2>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>Model</th>
            <th className="num">Requests</th>
            <th className="num">Tokens in</th>
            <th className="num">Tokens out</th>
            <th className="num">{costLabel(price_list)}</th>
            <th className="num">Median reply</th>
          </tr>
        </thead>
        <tbody>
          {models.map((usage) => (
            <tr key={`${usage.provider} ${usage.model}`}>
              <td>
                {usage.model} <span className="faint">{PROVIDER_LABELS[usage.provider]}</span>
              </td>
              <td className="num">{formatCount(usage.requests)}</td>
              <td className="num">{formatCount(usage.tokens_in)}</td>
              <td className="num">{formatCount(usage.tokens_out)}</td>
              <td className="num">{formatUsageCost(costOf(usage, price_list))}</td>
              <td className="num">{formatTook(usage.median_ms)}</td>
            </tr>
          ))}
          {!models.length && <NoneRow columns={6}>No request reached a model.</NoneRow>}
        </tbody>
      </TableBox>
    </section>
  );
}

// The saved reason with a capital. Without a status it's the row of all reasons after the ten most frequent.
function sayReason({ status, reason }: UsageReason) {
  if (status === null) return "Other reasons";
  if (reason === null) return "No reason saved";
  return reason.charAt(0).toUpperCase() + reason.slice(1);
}

function Why({ reasons, unanswered }: { reasons: UsageReason[]; unanswered: number }) {
  // "Other reasons" can be more than any single one.
  const most = Math.max(...reasons.map((reason) => reason.requests));

  return (
    <section className="card">
      <div className="card-h">
        <h2>Why refused or failed</h2>
        <span className="total">{counted(unanswered, "request")}</span>
      </div>
      {reasons.length ? (
        // Keyed by the numbers, so that all the bars grow again with other ones.
        <ul className="reasons" key={JSON.stringify(reasons)}>
          {reasons.map((reason) => (
            <li key={`${reason.status} ${reason.reason}`} className="toned" style={toned(LOOKS[reason.status ?? "other"])}>
              <span>
                {sayReason(reason)}
                {/* The bar's colour says which of the two, so it's also there in words. */}
                {reason.status && <span data-slot="visually-hidden"> ({reason.status})</span>}
              </span>
              <span>{formatCount(reason.requests)}</span>
              <div className="track" aria-hidden="true">
                <i className="widen" style={{ width: `${Math.max(1, (reason.requests / most) * 100)}%` }} />
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="nothing">Nothing was refused or failed.</p>
      )}
    </section>
  );
}
