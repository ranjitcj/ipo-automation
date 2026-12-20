import test from "node:test";
import assert from "node:assert/strict";
import { reviewerInputRecords, reviewerValue } from "../src/reviewerInputs.js";

test("saved proposed amount and evidence are retained across updates", () => {
  const result = reviewerInputRecords([
    { input_key: "proposed_amount", value_numeric: "590" },
    { input_key: "input_evidence", value_json: { proposed_amount: { source: "record" } } },
    { input_key: "net_worth", value_numeric: "19627" },
    { input_key: "proposed_amount", value_numeric: "595" },
    { input_key: "input_evidence", value_json: { net_worth: { source: "statement" } } }
  ]);
  assert.equal(reviewerValue(result.values.proposed_amount), "595");
  assert.equal(result.evidence.proposed_amount.source, "record");
  assert.equal(reviewerValue({ value_numeric: 0 }), "0");
});
