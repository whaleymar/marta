export const LINE_COLORS = {
  RED: "#cc0000",
  GOLD: "#f67705",
  BLUE: "#0274ba",
  GREEN: "#009544",
};

const DIRECTIONS = { N: "Northbound", S: "Southbound", E: "Eastbound", W: "Westbound" };

export const direction = (d) => DIRECTIONS[d] || d;

export function duration(seconds) {
  if (seconds == null) return "--";
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s ? `${m}m ${s}s` : `${m}m`;
}

export function distance(meters) {
  if (meters == null) return "--";
  const miles = meters / 1609.34;
  if (miles < 0.1) return `${Math.round(meters)} m`;
  return `${miles.toFixed(2)} mi (${(meters / 1000).toFixed(2)} km)`;
}

/** Compact schedule deviation for a list row, or null when near enough on time. */
export function delayBadge(seconds) {
  if (seconds == null) return null;
  if (seconds >= 60) return { label: `${duration(seconds)} late`, tone: seconds >= 300 ? "bad" : "warn" };
  if (seconds <= -60) return { label: `${duration(-seconds)} early`, tone: "warn" };
  return null;
}

/** MARTA reports schedule deviation in seconds: positive means running late. */
export function delayStatus(seconds) {
  if (seconds == null) return { label: "No schedule data", tone: "unknown" };
  if (seconds >= 300) return { label: `Delayed ${duration(seconds)}`, tone: "bad" };
  if (seconds >= 60) return { label: `Running ${duration(seconds)} behind`, tone: "warn" };
  if (seconds <= -60) return { label: `Running ${duration(-seconds)} ahead`, tone: "warn" };
  return { label: "On time", tone: "good" };
}
