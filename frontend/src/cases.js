export const normalizeCompany = value => String(value || "").trim().replace(/\s+/g, " ").toLocaleLowerCase();
export function groupCases(cases) {
  const groups = new Map();
  for (const item of cases) {
    const key = normalizeCompany(item.issuer_name);
    if (!groups.has(key)) groups.set(key, { key, name: item.issuer_name, cases: [] });
    groups.get(key).cases.push(item);
  }
  return [...groups.values()].sort((a, b) => a.name.localeCompare(b.name));
}
export const structureLabel = value => ({ OFS: "Offer for sale", FRESH: "Fresh issue", BOTH: "Fresh issue + offer for sale" }[value] || value || "Offer type not set");
export const statusLabel = value => ({ DRAFT: "Draft", APPROVED: "Reviewed", IN_REVIEW: "In review", PENDING: "Waiting", RUNNING: "In progress", FAILED: "Needs attention", COMPLETED: "Completed", DONE: "Completed", DONE_WITH_EXCEPTIONS: "Completed with issues", BLOCKED: "Blocked", NOT_APPLICABLE: "Not applicable" }[value] || String(value || "Draft").replaceAll("_", " ").toLowerCase());
export function displayDate(value) {
  if (!value) return "Date not recorded";
  const date = new Date(value.length === 10 ? value + "T12:00:00" : value);
  return Number.isNaN(date.getTime()) ? "Date not recorded" : date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
