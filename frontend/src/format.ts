const UNITS: [number, string][] = [
  [86400, "day"],
  [3600, "hour"],
  [60, "min"],
  [1, "sec"],
];

/** 5400 -> "1.5 hours" */
export function duration(seconds: number, decimals = 1): string {
  const [size, unit] = UNITS.find(([size]) => seconds >= size) ?? UNITS[3];
  const amount = Number((seconds / size).toFixed(decimals));
  const plural = amount !== 1 && (unit === "day" || unit === "hour") ? "s" : "";
  return `${amount} ${unit}${plural}`;
}

export function ago(time: string | null): string {
  if (!time) return "never";
  const seconds = (Date.now() - Date.parse(time)) / 1000;
  return seconds < 5 ? "just now" : `${duration(seconds, 0)} ago`;
}

export const dateTime = (time: string) =>
  new Date(time).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export const percent = (value: number | null) => (value === null ? "–" : `${value}%`);
