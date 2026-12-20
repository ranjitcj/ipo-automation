import test from "node:test";
import assert from "node:assert/strict";
import { groupCases, normalizeCompany, structureLabel, statusLabel, displayDate } from "../src/cases.js";
test("groups spelling variations without discarding individual cases", () => {
  const input = [{ id: "1", issuer_name: "Tonbo Imaging" }, { id: "2", issuer_name: " tonbo  imaging " }, { id: "3", issuer_name: "Other" }];
  const groups = groupCases(input);
  assert.equal(groups.length, 2);
  assert.deepEqual(groups.find(g => g.key === normalizeCompany("Tonbo Imaging")).cases.map(c => c.id), ["1", "2"]);
  assert.equal(input.length, 3);
});
test("case labels are understandable and missing dates are handled", () => {
  assert.equal(structureLabel("OFS"), "Offer for sale");
  assert.equal(statusLabel("IN_REVIEW"), "In review");
  assert.equal(displayDate(null), "Date not recorded");
});
