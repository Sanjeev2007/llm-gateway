const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const twoDigits = (number: number) => String(number).padStart(2, "0");

/** "20 Dec 14:30" in the browser's time zone, with the year when it isn't this year. */
export function formatWhen(iso: string) {
  const when = new Date(iso);
  const year = when.getFullYear() === new Date().getFullYear() ? "" : ` ${when.getFullYear()}`;
  const time = `${twoDigits(when.getHours())}:${twoDigits(when.getMinutes())}`;
  return `${when.getDate()} ${MONTHS[when.getMonth()]}${year} ${time}`;
}

/** "23 Nov 2026" from "2026-11-23": a day on the gateway's calendar, which no time zone moves. */
export function formatDay(date: string) {
  const [year, month, day] = date.split("-").map(Number);
  return `${day} ${MONTHS[month - 1]} ${year}`;
}

/** "20 Dec 2026, 14:30:05", for where the exact time matters. */
export function formatFullTime(iso: string) {
  const when = new Date(iso);
  const time = [when.getHours(), when.getMinutes(), when.getSeconds()].map(twoDigits).join(":");
  return `${when.getDate()} ${MONTHS[when.getMonth()]} ${when.getFullYear()}, ${time}`;
}

/** "2 min ago". */
export function formatAgo(iso: string) {
  // Never below 0: the browser's clock can be a little behind the gateway's.
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return `${seconds} s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  if (seconds < 172800) return "yesterday";
  return `${Math.floor(seconds / 86400)} days ago`;
}
