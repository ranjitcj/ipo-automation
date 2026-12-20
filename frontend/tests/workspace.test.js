import test from "node:test";
import assert from "node:assert/strict";
import { validReason, readable, apiUrl, errorMessage } from "../src/api.js";
test("corrections require a meaningful reason", () => {
  assert.equal(validReason(" short "), false);
  assert.equal(validReason("Verified against the source page"), true);
});
test("workspace labels and API paths remain readable", () => {
  assert.equal(readable("MANUAL_REVIEW"), "MANUAL REVIEW");
  assert.ok(apiUrl("/cases").endsWith("/api/v1/cases"));
});

test("upload errors explain the specific field", () => {
  assert.equal(errorMessage({ message: "Upload validation failed", details: { errors: [
    { field: "license_restricted", message: "Rating rationale must set license_restricted=true" }
  ] } }), "license restricted: Rating rationale must set license_restricted=true");
  assert.equal(errorMessage({ detail: [{ loc: ["body", "source_label"], msg: "Field required" }] }),
    "source label: Field required");
});
