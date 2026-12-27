// The apps closest to their requests a minute, each with a bar of what it sent in the last one. It's about now,
// whatever the map's timeframe and provider.
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { getHeadroom, type Headroom as Answer } from "../../api";
import { askWhileShown } from "../../shared/askWhileShown";
import { formatCount } from "../../shared/formatCount";

const ASK_EVERY_MS = 3_000; // like the map's news
const NEARLY_FULL = 0.95;

/** Asked every 3 seconds while the tab is shown. A failed ask leaves what's there, which is then old. */
function useHeadroom() {
  const [last, setLast] = useState<{ apps?: Answer["apps"]; old?: boolean }>({});

  useEffect(
    () =>
      askWhileShown(getHeadroom, ASK_EVERY_MS, (next) =>
        setLast((last) => (next ? { apps: next.apps } : { ...last, old: true }))
      ).stop,
    []
  );

  return last;
}

export function Headroom() {
  const { apps, old } = useHeadroom();
  if (!apps) return null;

  return (
    <section className="card headroom">
      <div className="card-h">
        <h2>Limit headroom</h2>
        <span className="thicker">requests in the last minute</span>
        {old && <span className="faint">may be out of date</span>}
      </div>
      <div className="card-b">
        {!apps.length && <p className="muted">No app has sent a request in the last minute.</p>}
        <ul>
          {apps.map(({ id, name, requests, limit }) => (
            <li key={id}>
              <Link to={`/apps/${id}?tab=settings#limits`} title={name}>
                {name}
              </Link>
              <span className={requests / limit >= NEARLY_FULL ? "nearly" : ""}>
                {formatCount(requests)} of {formatCount(limit)}
              </span>
              {/* The numbers beside it say the same. A limit that was lowered can be below what was sent. */}
              <div className="headroom-bar" aria-hidden="true">
                <i style={{ width: `${Math.min(100, (requests / limit) * 100)}%` }} />
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
