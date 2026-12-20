// Case inputs are append-only. The API returns records in version order.
export function reviewerInputRecords(rows = []) {
  const values = {};
  let evidence = {};
  for (const row of rows) {
    if (row.input_key === "input_evidence") {
      if (row.value_json && typeof row.value_json === "object") evidence = { ...evidence, ...row.value_json };
    } else {
      values[row.input_key] = row;
    }
  }
  return { values, evidence };
}

export function reviewerValue(row) {
  const value = row?.value_numeric ?? row?.value_json;
  if (value === null || value === undefined) return "";
  return Array.isArray(value) ? value.join(", ") : String(value);
}
