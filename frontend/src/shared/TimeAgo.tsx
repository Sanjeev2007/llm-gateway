import { formatAgo, formatFullTime } from "./formatWhen";

// "2 min ago", with the full time on hover. No time: "never".
export function TimeAgo({ iso }: { iso: string | null }) {
  if (!iso) {
    return "never";
  }
  return (
    <time dateTime={iso} title={formatFullTime(iso)}>
      {formatAgo(iso)}
    </time>
  );
}
