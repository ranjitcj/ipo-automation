import test from "node:test";
import assert from "node:assert/strict";
import { filterFields } from "../src/fields.js";

test("fields are searchable and ordered by review status", () => {
  const rows = ["verified", "not_available", "extracted_unverified"].map((status, id) => ({
    id, field_key: "net_worth", period_label: "FY24", validation_status: status, unit: "INR"
  }));
  assert.deepEqual(filterFields(rows, "net worth").map(r => r.validation_status),
    ["extracted_unverified", "not_available", "verified"]);
  assert.equal(filterFields(rows, "FY24 unverified").length, 1);
  assert.equal(filterFields(rows, "missing").length, 0);
});
