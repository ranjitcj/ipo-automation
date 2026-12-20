const priority = { extracted_unverified: 0, not_available: 1, verified: 2 };

export function filterFields(rows, query = "") {
  const terms = query.toLowerCase().trim().replaceAll("_", " ").split(/\s+/).filter(Boolean);
  return rows.filter(row => {
    const text = [row.field_key, row.period_label, row.validation_status, row.unit]
      .join(" ").toLowerCase().replaceAll("_", " ");
    return terms.every(term => text.includes(term));
  }).sort((a, b) => (priority[a.validation_status] ?? 3) - (priority[b.validation_status] ?? 3)
    || String(a.field_key).localeCompare(String(b.field_key))
    || String(a.period_label).localeCompare(String(b.period_label))
    || String(a.id).localeCompare(String(b.id)));
}
