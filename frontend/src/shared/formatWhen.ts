const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const twoDigits = (number: number) => String(number).padStart(2, "0");

/** "20 Dec 14:30" in the browser's time zone, with the year when it isn't this year. */
export function formatWhen(iso: string) {
  const when = new Date(iso);
  const year = when.getFullYear() === new Date().getFullYear() ? "" : ` ${when.getFullYear()}`;
  const time = `${twoDigits(when.getHours())}:${twoDigits(when.getMinutes())}`;
  return `${when.getDate()} ${MONTHS[when.getMonth()]}${year} ${time}`;
}
