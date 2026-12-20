import { reviewerInputRecords, reviewerValue } from "./reviewerInputs.js";
import { useEffect, useRef, useState } from "react";
import { apiUrl, baseUrl, request, send, validReason, readable } from "./api";
import { filterFields } from "./fields";
import { groupCases, normalizeCompany, structureLabel, statusLabel, displayDate } from "./cases";

const tabs = ["Documents", "Fields", "Exceptions", "Metrics & policy", "Review", "Outputs", "History"];
const paths = ["documents", "fields", "exceptions", "metrics", "versions", "outputs", "review-history"];
const docTypes = ["RHP", "ANCHOR_LETTER", "NSE_ISSUE_INFO", "NSE_POST_ANCHOR", "PRICE_BAND_AD",
  "RATING_RATIONALE", "POLICY_EXTRACT", "EXPOSURE_SUMMARY", "SNAPSHOT", "EXPECTED_WORKING", "PREVIOUS_NOTE"];
const timestampedTypes = new Set(["SNAPSHOT", "NSE_ISSUE_INFO", "NSE_POST_ANCHOR", "PRICE_BAND_AD"]);
const today = () => new Date().toISOString().slice(0, 10);
function Badge({ children }) { return <span className="badge">{readable(children)}</span>; }
function Empty({ children = "No records yet." }) { return <p className="muted">{children}</p>; }
function Reason({ value, onChange }) {
  return <label>Reason <textarea value={value} onChange={e => onChange(e.target.value)}
    placeholder="At least 10 characters" required minLength={10} /></label>;
}
function CaseLibrary({ cases, id, choose, onCreate }) {
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState("");
  useEffect(() => {
    const current = cases.find(c => c.id === id);
    if (current) setExpanded(normalizeCompany(current.issuer_name));
  }, [id, cases]);
  const groups = groupCases(cases);
  const filtered = groups.filter(g => g.key.includes(normalizeCompany(query)));
  return <aside className="library">
    <div className="library-title"><div><p className="eyebrow">Workspace</p><h2>Case library</h2></div>
      <button className="new-button" onClick={onCreate}>+ New case</button></div>
    <label className="search-label">Find a company<input type="search" placeholder="Search companies…" value={query} onChange={e => setQuery(e.target.value)} /></label>
    <div className="library-count">{filtered.length} {filtered.length === 1 ? "company" : "companies"} · {filtered.reduce((n, g) => n + g.cases.length, 0)} cases</div>
    <div className="company-list">{filtered.map(g => {
      const isOpen = expanded === g.key || !!query.trim();
      const containsActive = g.cases.some(c => c.id === id);
      return <div className={"company-group" + (containsActive ? " selected-group" : "")} key={g.key}>
        <button className="company-button" aria-expanded={isOpen} onClick={() => setExpanded(isOpen ? "" : g.key)}>
          <span className="company-initial" aria-hidden="true">{g.name.charAt(0).toUpperCase()}</span>
          <span className="company-name"><strong>{g.name}</strong><small>{g.cases.length} {g.cases.length === 1 ? "case" : "cases"}</small></span>
          <span className="chevron" aria-hidden="true">{isOpen ? "−" : "+"}</span>
        </button>
        {isOpen && <div className="case-options">{g.cases.map((c, index) =>
          <button key={c.id} className={"case-option" + (c.id === id ? " chosen" : "")} onClick={() => choose(c.id)} aria-current={c.id === id ? "true" : undefined}>
            <strong>Case {g.cases.length - index} · {structureLabel(c.structure)}</strong>
            <small>{displayDate(c.reference_date || c.created_at)} · {statusLabel(c.approval_status)}</small>
            <small>Ref {c.id.slice(0, 8)} · Version {c.current_version}</small>
          </button>)}</div>}
      </div>;
    })}</div>
    {!filtered.length && <Empty>{query ? "No companies match your search." : "No cases yet. Create a case to get started."}</Empty>}
    <p className="library-help">Cases for the same company are grouped here. Each case keeps its own documents and review history.</p>
  </aside>;
}
function CreateDialog({ cases, done, close, fail, choose }) {
  const [name, setName] = useState("");
  const [structure, setStructure] = useState("OFS");
  const [regime, setRegime] = useState("MAINBOARD");
  const [referenceDate, setReferenceDate] = useState("");
  const [separate, setSeparate] = useState(false);
  const [saving, setSaving] = useState(false);
  const [dialogError, setDialogError] = useState("");
  useEffect(() => {
    const onKey = e => { if (e.key === "Escape") close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  const matches = name.trim() ? cases.filter(c => normalizeCompany(c.issuer_name) === normalizeCompany(name)) : [];
  async function submit(e) {
    e.preventDefault();
    if (!name.trim() || (matches.length && !separate) || saving) return;
    setSaving(true);
    try { const c = await send("/cases", { issuer_name: name.trim(), structure, regime, reference_date: referenceDate || null }); done(c.id); }
    catch (err) { setDialogError(err.message); setSaving(false); }
  }
  return <div className="modal-backdrop" onClick={close}><section className="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title" onClick={e => e.stopPropagation()}>
    <div className="dialog-heading"><div><p className="eyebrow">Case library</p><h2 id="dialog-title">Create a case</h2></div>
      <button className="secondary" onClick={close} aria-label="Close">Close</button></div>
    <form className="stack" onSubmit={submit}>
      {dialogError && <p role="alert" className="error">{dialogError}</p>}
      <label>Company name<input autoFocus required value={name} onChange={e => { setName(e.target.value); setSeparate(false); }} placeholder="e.g. Tonbo Imaging India Limited" /></label>
      {matches.length > 0 && <div className="duplicate-note"><strong>This company already has cases.</strong>
        <p>Open an existing case to continue its review, or confirm that you need a separate case.</p>
        {matches.map(c => <button type="button" className="secondary match-button" key={c.id} onClick={() => choose(c.id)}>
          Open {c.id.slice(0, 8)} · {displayDate(c.reference_date || c.created_at)}</button>)}
        <label className="check"><input type="checkbox" checked={separate} onChange={e => setSeparate(e.target.checked)} /> Create a separate case for this company</label>
      </div>}
      <label>Offer structure<select value={structure} onChange={e => setStructure(e.target.value)}>
        {["OFS", "FRESH", "BOTH"].map(x => <option key={x} value={x}>{structureLabel(x)}</option>)}</select></label>
      <label>Listing market<select value={regime} onChange={e => setRegime(e.target.value)}>
        <option value="MAINBOARD">Mainboard</option><option value="SME">SME</option></select></label>
      <label>Issue reference date (optional)<input type="date" value={referenceDate} onChange={e => setReferenceDate(e.target.value)} /></label>
      <button disabled={saving || (matches.length > 0 && !separate)}>{saving ? "Creating…" : "Create case"}</button>
    </form>
  </section></div>;
}
function Upload({ id, actor, refresh, fail }) {
  const [file, setFile] = useState(null);
  const [licenseRestricted, setLicenseRestricted] = useState(false);
  const [type, setType] = useState("RHP");
  const [owner, setOwner] = useState("issuer");
  const [level, setLevel] = useState("PUBLIC");
  const [date, setDate] = useState(today());
  const [snapshotTime, setSnapshotTime] = useState("");
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  async function submit(e) {
    e.preventDefault();
    if (!actor.trim() || !file) { fail("Enter a reviewer name and choose a file."); return; }
    const data = new FormData();
    data.append("file", file); data.append("actor", actor);
    data.append("metadata", JSON.stringify({ document_type: type, source_owner: owner,
      confidentiality: level, version_date: date,
      license_restricted: type === "RATING_RATIONALE" && licenseRestricted }));
    if (timestampedTypes.has(type)) {
      data.append("source_label", label);
      data.append("retrieved_at", new Date(snapshotTime).toISOString());
      if (url) data.append("source_url", url);
    }
    try { await request("/cases/" + id + (timestampedTypes.has(type) ? "/snapshots" : "/documents"), { method: "POST", body: data }); refresh(); e.target.reset(); setFile(null); }
    catch (err) { fail(err.message); }
  }
  return <details><summary>Upload document</summary><form className="stack" onSubmit={submit}>
    <label>Document type <select value={type} onChange={e => { setType(e.target.value); setLicenseRestricted(false); }}>{docTypes.map(x => <option key={x} value={x}>{readable(x)}</option>)}</select></label>
    <label>Source owner <select value={owner} onChange={e => setOwner(e.target.value)}>
      {["issuer", "exchange", "internal policy owner", "approved public provider"].map(x => <option key={x}>{x}</option>)}</select></label>
    <label>Classification <select value={level} onChange={e => setLevel(e.target.value)}>
      {["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"].map(x => <option key={x}>{x}</option>)}</select></label>
    <label>Document date <input type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
    {type === "RATING_RATIONALE" && <div className="duplicate-note">
      <strong>Rating document licence</strong>
      <p>The app requires rating rationales to be handled as licence-restricted documents. Check the applicable licence terms before uploading.</p>
      <label className="check"><input type="checkbox" required checked={licenseRestricted} onChange={e => setLicenseRestricted(e.target.checked)} />
        Confirm licence-restricted handling for this document</label></div>}
    {timestampedTypes.has(type) && <><label>Source label <input required value={label} onChange={e => setLabel(e.target.value)} /></label>
      <label>Retrieved at <input type="datetime-local" required value={snapshotTime} onChange={e => setSnapshotTime(e.target.value)} /></label>
      <label>Source URL <input type="url" value={url} onChange={e => setUrl(e.target.value)} /></label></>}
    <label>File <input type="file" required onChange={e => setFile(e.target.files[0])} /></label>
    <button>Upload</button>
  </form></details>;
}
function localDateTime(value) {
  if (!value) return "";
  const text = /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + "Z";
  const d = new Date(text);
  if (Number.isNaN(d.getTime())) return "";
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
function DocumentCard({ document: r, actor, refresh, fail }) {
  const [editing, setEditing] = useState(false);
  const [lifecycle, setLifecycle] = useState("");
  const [lifecycleReason, setLifecycleReason] = useState("");
  const [date, setDate] = useState(r.version_date);
  const [owner, setOwner] = useState(r.source_owner || "issuer");
  const [level, setLevel] = useState(r.confidentiality);
  const [retrieved, setRetrieved] = useState(localDateTime(r.retrieved_at));
  const [label, setLabel] = useState(r.source_label || "");
  const [url, setUrl] = useState(r.source_url_text || "");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const snapshot = timestampedTypes.has(r.doc_type);
  function cancel() {
    setDate(r.version_date); setOwner(r.source_owner || "issuer"); setLevel(r.confidentiality);
    setRetrieved(localDateTime(r.retrieved_at)); setLabel(r.source_label || "");
    setUrl(r.source_url_text || ""); setReason(""); setEditing(false);
  }
  async function submit(e) {
    e.preventDefault();
    if (!actor.trim() || !validReason(reason) || saving) return;
    let retrievedAt = r.retrieved_at || null;
    if (snapshot && retrieved !== localDateTime(r.retrieved_at)) retrievedAt = new Date(retrieved).toISOString();
    if (retrievedAt && !/(?:Z|[+-]\d\d:\d\d)$/.test(retrievedAt)) retrievedAt += "Z";
    setSaving(true);
    try {
      await send("/documents/" + r.id + "/details", { version_date: date, source_owner: owner,
        confidentiality: level, retrieved_at: retrievedAt, source_label: label || null,
        source_url_text: url || null, reviewer: actor, reason }, "PATCH");
      setEditing(false); refresh();
    } catch (err) { fail(err.message); } finally { setSaving(false); }
  }
  async function changeLifecycle(e) {
    e.preventDefault();
    if (!actor.trim() || !validReason(lifecycleReason) || saving) return;
    setSaving(true);
    try {
      await send("/documents/" + r.id + "/" + lifecycle, { reviewer: actor, reason: lifecycleReason });
      setLifecycle(""); setLifecycleReason(""); refresh();
    } catch (err) { fail(err.message); } finally { setSaving(false); }
  }
  return <article><div className="document-heading"><strong>{r.file_name}</strong>
    <div className="document-actions">{!r.removed && <button className="secondary" onClick={() => {
      setLifecycle(""); editing ? cancel() : setEditing(true);
    }}>{editing ? "Cancel edit" : "Edit details"}</button>}
    <button className="secondary" onClick={() => { setEditing(false); setLifecycle(lifecycle ? "" : r.removed ? "restore" : "remove"); setLifecycleReason(""); }}>
      {lifecycle ? "Cancel" : r.removed ? "Restore" : "Remove from case"}</button></div></div>
    <p><Badge>{r.doc_type}</Badge> · Document date {r.version_date} · {r.confidentiality}</p>
    {r.removed && <p className="muted">Removed from this case · retained in history</p>}
    {r.retrieved_at && <p>Retrieved {r.retrieved_at}</p>}
    {lifecycle && <form className="stack" onSubmit={changeLifecycle}>
      <p>{lifecycle === "remove" ? "Remove this document from future processing? Its original file and history will be retained. Process the case again afterward." : "Restore this document to the case?"}</p>
      <Reason value={lifecycleReason} onChange={setLifecycleReason} />
      <button disabled={!actor.trim() || !validReason(lifecycleReason) || saving}>{lifecycle === "remove" ? "Confirm removal" : "Confirm restoration"}</button>
      {!actor.trim() && <p className="muted">Enter your reviewer name above to continue.</p>}
    </form>}
    {editing && <form className="stack" onSubmit={submit}>
      <p className="muted">Correct the recorded details. The original file stays unchanged and the correction is recorded in history.</p>
      <label>Document date<input type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
      <label>Source owner<select value={owner} onChange={e => setOwner(e.target.value)}>
        {["issuer", "exchange", "internal policy owner", "approved public provider"].map(x => <option key={x}>{x}</option>)}</select></label>
      <label>Classification<select value={level} onChange={e => setLevel(e.target.value)}>
        {["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"].map(x => <option key={x}>{x}</option>)}</select></label>
      {snapshot && <><label>Source label<input required value={label} onChange={e => setLabel(e.target.value)} /></label>
        <label>Retrieved at<input type="datetime-local" required value={retrieved} onChange={e => setRetrieved(e.target.value)} /></label>
        <label>Source URL<input type="url" value={url} onChange={e => setUrl(e.target.value)} /></label></>}
      <Reason value={reason} onChange={setReason} />
      <button disabled={!actor.trim() || !validReason(reason) || saving}>{saving ? "Saving…" : "Save corrected details"}</button>
      {!actor.trim() && <p className="muted">Enter your reviewer name above to save.</p>}
    </form>}
  </article>;
}
function FieldBrowser({ rows, selected, select, actor, refresh, fail, query, setQuery }) {
  const visible = filterFields(rows, query);
  const scrollArea = useRef(null);
  useEffect(() => {
    const area = scrollArea.current;
    const active = area?.querySelector(".field-row.selected");
    if (!active) return;
    const bounds = area.getBoundingClientRect();
    const item = active.getBoundingClientRect();
    if (item.top < bounds.top) area.scrollTop -= bounds.top - item.top;
    else if (item.bottom > bounds.bottom) area.scrollTop += item.bottom - bounds.bottom;
  }, [selected?.id, query]);
  function refreshAfterReview(advance = false) {
    const index = visible.findIndex(row => row.id === selected?.id);
    const next = advance && index >= 0 ? visible[index + 1] : null;
    refresh(next?.id || null);
  }
  return <div className="split field-browser">
    <div className="field-sidebar">
      <label>Search fields<input type="search" placeholder="Search field, period or status"
        value={query} onChange={e => setQuery(e.target.value)} /></label>
      <p className="muted" aria-live="polite">{visible.length} of {rows.length} fields</p>
      <div className="field-scroll" ref={scrollArea} aria-label="Extracted field list">
        {!visible.length && <Empty>No matching fields.</Empty>}
        {visible.map(r => <button type="button" className={"field-row" + (selected?.id === r.id ? " selected" : "")}
          key={r.id} aria-pressed={selected?.id === r.id} onClick={() => select(r)}>
          {readable(r.field_key)} - {r.period_label} <Badge>{r.validation_status}</Badge></button>)}
      </div>
    </div>
    {selected ? <Evidence key={selected.id} field={selected} actor={actor} refresh={refreshAfterReview} fail={fail} />
      : <p className="muted">Select a field to view its source and review options.</p>}
  </div>;
}

function Evidence({ field, actor, refresh, fail }) {
  const [data, setData] = useState(null);
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => { let active = true; request("/fields/" + field.id + "/evidence")
    .then(x => active && setData(x)).catch(err => active && fail(err.message)); return () => { active = false; }; }, [field.id]);
  async function correct(e) {
    e.preventDefault();
    if (!validReason(reason) || !actor.trim()) { fail("Enter a reviewer and a reason of at least 10 characters."); return; }
    try { await send("/fields/" + field.id + "/correct", { new_value: value, unit: field.unit, reason, reviewer: actor }); refresh(); }
    catch (err) { fail(err.message); }
  }
  async function changeVerification(undo = false) {
    if (!actor.trim() || saving) return;
    setSaving(true);
    try {
      await send("/fields/" + field.id + (undo ? "/undo-verification" : "/verify"), { reviewer: actor });
      setEditing(false); refresh(!undo);
    } catch (err) { fail(err.message); }
    finally { setSaving(false); }
  }
  const canVerify = field.validation_status === "extracted_unverified" &&
    (field.value_numeric != null || field.value_text != null) && field.document_id && field.page_no && data?.excerpt;
  return <div className="evidence"><h3>{readable(field.field_key)} · {field.period_label}</h3>
    <Badge>{field.validation_status}</Badge><p>{field.value_numeric ?? field.value_text ?? "Unavailable"} {field.unit}</p>
    <p className="muted">Document {field.document_id || "unavailable"} · page {field.page_no || "unavailable"}</p>
    {data?.excerpt && <blockquote>{data.excerpt}</blockquote>}
    {data?.image_url && <img className="page-image" src={baseUrl + data.image_url} alt="Cited source page" />}
    {canVerify && <button className="secondary" disabled={saving || !actor.trim()}
      onClick={() => changeVerification()}>Mark as verified</button>}
    {field.can_undo_verification && <button className="secondary" disabled={saving || !actor.trim()}
      onClick={() => changeVerification(true)}>Undo verification</button>}
    {(canVerify || field.can_undo_verification) && !actor.trim() &&
      <p className="form-hint">Enter your reviewer name above to continue.</p>}
    <button className="secondary" onClick={() => { setEditing(!editing); setReason(""); }}>{editing ? "Cancel correction" : "Correct field"}</button>
    {editing && <form className="stack" onSubmit={correct}><label>Corrected value ({field.unit})
      <input required value={value} onChange={e => setValue(e.target.value)} /></label>
      <Reason value={reason} onChange={setReason} /><button disabled={!validReason(reason) || !actor.trim()}>Save correction</button></form>}
  </div>;
}
function IssueConsole({ rows, actor, refresh, fail }) {
  const [showClosed, setShowClosed] = useState(false);
  const open = rows.filter(row => row.status === "OPEN");
  const closed = rows.filter(row => row.status !== "OPEN");
  return <section><h2>Exception console</h2>
    <label className="check"><input type="checkbox" checked={showClosed}
      onChange={e => setShowClosed(e.target.checked)} /> Show resolved and closed issues ({closed.length})</label>
    <p className="muted">{open.length} open issues</p>
    {!open.length && <Empty>No open issues.</Empty>}
    {open.map(r => <ExceptionItem key={r.id} item={r} actor={actor} refresh={refresh} fail={fail} />)}
    {showClosed && closed.map(r => <ExceptionItem key={r.id} item={r} actor={actor} refresh={refresh} fail={fail} />)}
  </section>;
}
function ExceptionItem({ item, actor, refresh, fail }) {
  const [selected, setSelected] = useState(0);
  const [reason, setReason] = useState("");
  const refs = (item.source_refs_json || []).filter(x => x.value != null && x.document_id);
  async function resolve(e) {
    e.preventDefault(); const ref = refs[selected];
    if (!ref || !validReason(reason) || !actor.trim()) return;
    try { await send("/exceptions/" + item.id + "/resolve", { selected_value: String(ref.value),
      selected_source: ref.document_id, reason, reviewer: actor, manual: false }); refresh(); }
    catch (err) { fail(err.message); }
  }
  return <article><Badge>{item.type}</Badge> <Badge>{item.severity || item.materiality}</Badge> <Badge>{item.status}</Badge>
    <h3>{readable(item.field_key)} · {item.period_label}</h3><p>{item.message}</p>
    {item.type === "CONFLICT" && item.status === "OPEN" && refs.length > 0 && <form className="stack" onSubmit={resolve}>
      <label>Source value <select value={selected} onChange={e => setSelected(Number(e.target.value))}>
        {refs.map((r, i) => <option key={i} value={i}>{r.value} · {r.document_id} p.{r.page}</option>)}</select></label>
      <Reason value={reason} onChange={setReason} /><button disabled={!validReason(reason) || !actor.trim()}>Resolve conflict</button>
    </form>}</article>;
}
function Review({ id, actor, caseInfo, refresh, fail, onRegenerate, regenerating }) {
  const [context, setContext] = useState(null);
  const [acks, setAcks] = useState({});
  const [savedAcks, setSavedAcks] = useState({});
  const [savingAcks, setSavingAcks] = useState(false);
  const [ackMessage, setAckMessage] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [reason, setReason] = useState("");
  useEffect(() => {
    let live = true;
    request("/cases/" + id + "/review-context").then(data => {
      if (!live) return;
      const notes = data.saved_acknowledgements || {};
      setContext(data); setAcks(notes); setSavedAcks(notes);
    }).catch(err => live && fail(err.message));
    return () => { live = false; };
  }, [id, caseInfo.current_version]);
  const notesChanged = !!context && context.acknowledgement_ids.some(k =>
    (acks[k] || "").trim() !== (savedAcks[k] || "").trim());
  async function saveAcks() {
    if (!notesChanged || !actor.trim() || savingAcks) return;
    setSavingAcks(true); setAckMessage("");
    try {
      const result = await send("/cases/" + id + "/acknowledgements", {
        reviewer: actor, version: caseInfo.current_version, acknowledgements: acks }, "PUT");
      setSavedAcks(result.acknowledgements); setAcks(result.acknowledgements);
      setAckMessage("Review notes saved.");
    } catch (err) { fail(err.message); } finally { setSavingAcks(false); }
  }
  async function approve(e) {
    e.preventDefault();
    if (!context || !confirmed || !actor.trim() || context.acknowledgement_ids.some(k => !acks[k]?.trim())) return;
    try { await send("/cases/" + id + "/approve", { ...context, reviewer: actor,
      version: caseInfo.current_version, acknowledgements: acks }); refresh(); }
    catch (err) { fail(err.message); }
  }
  async function regenerate(e) {
    e.preventDefault();
    try { await onRegenerate(reason); }
    catch (err) { fail(err.message); }
  }
  return <section><h2>Human review</h2><p>Approval locks the appraisal version. It does not authorize an investment.</p>
    <ol className="review-guide">
      <li>Check source documents and resolve conflicts in Issues.</li>
      <li>Confirm the applicable policy and enter only authorised, evidenced inputs.</li>
      <li>Review draft downloads and record a rationale for each remaining critical exception.</li>
      <li>Approve the appraisal version only after your review is complete.</li>
    </ol>
    <PolicyConfirmation id={id} actor={actor} context={context} refresh={refresh} fail={fail} disabled={caseInfo.approval_status === "APPROVED"} />
    <ReviewerInput id={id} actor={actor} refresh={refresh} fail={fail} disabled={caseInfo.approval_status === "APPROVED"} />
    <TransactionReview id={id} actor={actor} refresh={refresh} fail={fail} disabled={caseInfo.approval_status === "APPROVED"} />
    <NarrativeSettings id={id} actor={actor} refresh={refresh} fail={fail} disabled={caseInfo.approval_status === "APPROVED"} />
    <form className="stack" onSubmit={approve}>
      <h3>Critical exceptions to acknowledge</h3>
      {context && !context.acknowledgement_ids.length && <p>No critical exceptions require acknowledgement.</p>}
      {context?.acknowledgement_items?.map(item => <div className="review-item" key={item.id}>
        <strong>{readable(item.field_key)} · {item.period || "N/A"}</strong>
        <p>{readable(item.type)}{item.severity ? " · " + readable(item.severity) : ""}</p>
        <p>{item.message}</p>
        <label>Review rationale for {readable(item.field_key)}
          <textarea required placeholder="Record the evidence reviewed, outcome and any outstanding action."
            readOnly={caseInfo.approval_status === "APPROVED"}
            value={acks[item.id] || ""} onChange={e => { setAcks(prev => ({ ...prev, [item.id]: e.target.value })); setAckMessage(""); }} /></label>
      </div>)}
      {!!context?.acknowledgement_ids.length && caseInfo.approval_status !== "APPROVED" &&
        <button type="button" className="secondary" onClick={saveAcks}
          disabled={!notesChanged || !actor.trim() || savingAcks}>{savingAcks ? "Saving…" : "Save acknowledgement notes"}</button>}
      {ackMessage && <p role="status">{ackMessage}</p>}
      <label className="check"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />
        I have reviewed this version and its open exceptions.</label>
      <button disabled={!context || !confirmed || !actor.trim() || caseInfo.approval_status === "APPROVED" ||
        context.acknowledgement_ids.some(k => !acks[k]?.trim())}>Approve appraisal version</button>
    </form>
    <form className="stack" onSubmit={regenerate}><Reason value={reason} onChange={setReason} />
      <button disabled={regenerating || !actor.trim() || !validReason(reason)}>{regenerating ? "Regenerating…" : "Regenerate new version"}</button></form>
  </section>;
}
const stageLabels = {
  INGEST: "Check documents", PARSE: "Read document pages", EXTRACT: "Extract offer and financial data",
  VALIDATE: "Validate evidence", CALCULATE: "Calculate metrics", POLICY: "Check investment policy",
  REG_CHECK: "Check regulatory status", GENERATE: "Prepare draft outputs", REVIEW: "Human review"
};
function ProcessingProgress({ run, pollError, approvalStatus }) {
  const stages = Object.entries(run.stage_statuses || {});
  const automated = stages.filter(([key]) => key !== "REVIEW");
  const finished = automated.filter(([, value]) => !["PENDING", "RUNNING"].includes(value.status)).length;
  const running = stages.find(([, value]) => value.status === "RUNNING");
  return <details className="processing" open><summary>Processing · {statusLabel(run.status)}</summary>
    <p className="muted">{finished} of {automated.length} automated steps finished.
      {running && " Current step: " + (stageLabels[running[0]] || readable(running[0])) + "."}</p>
    <progress value={finished} max={automated.length || 1} aria-label="Automated steps completed" />
    {running && <p className="muted">Reading and extracting large documents can take several minutes. This view updates automatically.</p>}
    {pollError && <p role="status" className="muted">Progress refresh interrupted. Retrying automatically.</p>}
    <div className="stage-list">{stages.map(([key, value]) => <div className="stage-row" key={key}>
      <span>{stageLabels[key] || readable(key)}</span><span><Badge>{key === "REVIEW" && approvalStatus === "APPROVED"
        ? "Reviewed" : statusLabel(value.status)}</Badge>
      {value.elapsed_seconds != null && <small> · {value.elapsed_seconds}s</small>}</span>
    </div>)}</div>
    {run.status === "FAILED" && <p role="alert" className="error">Processing failed. Retry regeneration or check the backend logs. Reference: {run.error_id || "unavailable"}.</p>}
    {run.status === "DONE_WITH_EXCEPTIONS" && <p className="muted">Draft processing finished with issues. Review Issues and Calculations &amp; policy before approval.</p>}
  </details>;
}
export default function App() {
  const [health, setHealth] = useState("Checking");
  useEffect(() => {
    let live = true;
    fetch(baseUrl + "/api/v1/health").then(response => {
      if (live) setHealth(response.ok ? "Connected" : "Unavailable");
    }).catch(() => { if (live) setHealth("Unavailable"); });
    return () => { live = false; };
  }, []);
  const [cases, setCases] = useState([]);
  const [id, setId] = useState("");
  const [info, setInfo] = useState(null);
  const [tab, setTab] = useState("Documents");
  const [rows, setRows] = useState([]);
  const [extra, setExtra] = useState([]);
  const [selected, setSelected] = useState(null);
  const [fieldQuery, setFieldQuery] = useState("");
  const nextFieldId = useRef(null);
  const [actor, setActor] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [revision, setRevision] = useState(0);
  const [run, setRun] = useState(null);
  const [pollError, setPollError] = useState(false);
  const refresh = (nextId = null) => { nextFieldId.current = nextId; setRevision(x => x + 1); setSelected(null); setError(""); };
  useEffect(() => { let live = true; request("/cases").then(x => { if (live) setCases(x); })
    .catch(e => live && setError(e.message)); return () => { live = false; }; }, [revision]);
  useEffect(() => {
    if (!id) { setInfo(null); setRows([]); return; }
    let live = true; setLoading(true); setRows([]); setExtra([]); setSelected(null);
    const path = paths[tabs.indexOf(tab)];
    Promise.all([request("/cases/" + id), request("/cases/" + id + "/" + path + (tab === "Documents" ? "?include_removed=true" : "")),
      tab === "Metrics & policy" ? request("/cases/" + id + "/policy-tests") : Promise.resolve([])])
      .then(([c, r, x]) => { if (live) { setInfo(c); setRows(r); setExtra(x);
        if (tab === "Fields" && nextFieldId.current) {
          setSelected(r.find(row => row.id === nextFieldId.current) || null); nextFieldId.current = null;
        }
      } })
      .catch(e => live && setError(e.message)).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [id, tab, revision]);
  useEffect(() => {
    if (!id) return;
    let live = true;
    request("/cases/" + id).then(c => c.latest_run
      ? request("/cases/" + id + "/runs/" + c.latest_run) : null)
      .then(r => { if (live && r) setRun(r); }).catch(e => live && setError(e.message));
    return () => { live = false; };
  }, [id]);
  const runId = run?.id;
  const runActive = ["PENDING", "RUNNING"].includes(run?.status);
  useEffect(() => {
    if (!id || !runId || !runActive) return;
    let live = true;
    let timer;
    async function poll() {
      try {
        const next = await request("/cases/" + id + "/runs/" + runId);
        if (!live) return;
        setPollError(false);
        setRun(next);
        if (!["PENDING", "RUNNING"].includes(next.status)) refresh();
        else timer = setTimeout(poll, 5000);
      } catch {
        if (live) { setPollError(true); timer = setTimeout(poll, 10000); }
      }
    }
    timer = setTimeout(poll, 5000);
    return () => { live = false; clearTimeout(timer); };
  }, [id, runId, runActive]);
  async function startRun() {
    try { setError(""); setRun(await send("/cases/" + id + "/run", {})); }
    catch (e) { setError(e.message); }
  }
  async function startRegeneration(reason) {
    setError("");
    try {
      const next = await send("/cases/" + id + "/outputs/queue", { reviewer: actor, reason });
      setRun(next);
      refresh();
    } catch (e) { setError(e.message); }
  }
  function changeCase(value) { nextFieldId.current = null; setFieldQuery(""); setId(value); setRun(null); setPollError(false); setInfo(null); setTab("Documents"); setError(""); }
  const [creating, setCreating] = useState(false);
  const [showRemoved, setShowRemoved] = useState(false);
  function choose(value) { changeCase(value); setCreating(false); }
  const current = info?.id === id ? info : cases.find(c => c.id === id);
  return <div className="app-frame">
    <header className="topbar"><div className="brand"><span className="brand-mark" aria-hidden="true">A</span>
      <div><strong>AUreka</strong><span>IPO workspace</span></div></div>
      <div className="connection"><span className={"connection-dot " + (health === "Connected" ? "online" : "")} />{health === "Connected" ? "Workspace connected" : health === "Checking" ? "Connecting…" : "Workspace unavailable"}</div>
    </header>
    <div className="shell">
      <div className="page-heading"><div><p className="eyebrow">Investment operations</p><h1>IPO review workspace</h1>
        <p>Organise offer documents, review evidence and prepare appraisal outputs.</p></div></div>
      <div className="banner"><strong>Human review required</strong><span>Drafts may contain missing or unverified information. Authorised reviewers make all approval and investment decisions.</span></div>
      <div className="layout">
        <CaseLibrary cases={cases} id={id} choose={choose} onCreate={() => { setError(""); setCreating(true); }} />
        <main>
          {error && <p role="alert" className="error">{error}</p>}
          {!id ? <div className="welcome"><div className="welcome-icon" aria-hidden="true">▤</div>
            <p className="eyebrow">Getting started</p><h2>Choose a case to review</h2>
            <p>Open a company in the case library, then select the relevant offer case. You can review its documents, findings and outputs in one place.</p>
            <button onClick={() => setCreating(true)}>Create a new case</button>
          </div> : <>
            {current && <div className="case-head"><div><p className="eyebrow">Selected case · {current.id.slice(0, 8)}</p>
              <h2>{current.issuer_name}</h2><div className="case-meta"><span>{structureLabel(current.structure)}</span><span>{current.regime === "MAINBOARD" ? "Mainboard" : current.regime}</span>
              <span>{statusLabel(current.approval_status)}</span><span>Version {current.current_version}</span></div></div>
              <button onClick={startRun} disabled={runActive || current.approval_status === "APPROVED"}>Process case</button></div>}
            <div className="reviewer"><label>Reviewer name<input value={actor} onChange={e => setActor(e.target.value)} placeholder="Enter your name for review actions" /></label></div>
            {run && <ProcessingProgress run={run} pollError={pollError} approvalStatus={current?.approval_status} />}
            <nav className="workspace-nav" aria-label="Case sections">{tabs.map(t => <button key={t} className={tab === t ? "active" : "secondary"}
              aria-current={tab === t ? "page" : undefined} onClick={() => { setTab(t); setError(""); }}>{({ Fields: "Extracted data", Exceptions: "Issues", "Metrics & policy": "Calculations & policy", Outputs: "Downloads", History: "History" })[t] || t}</button>)}</nav>
        {loading ? <Empty>Loading…</Empty> : <>
          {tab === "Documents" && <section><h2>Source documents</h2><Upload id={id} actor={actor} refresh={refresh} fail={setError} />
            {rows.some(r => r.removed) && <label className="check"><input type="checkbox" checked={showRemoved} onChange={e => setShowRemoved(e.target.checked)} /> Show removed documents</label>}
            {!rows.some(r => !r.removed) && <Empty>No active documents yet.</Empty>}
            {rows.filter(r => showRemoved || !r.removed).map(r => <DocumentCard key={r.id + ":" + revision} document={r} actor={actor} refresh={refresh} fail={setError} />)}</section>}
          {tab === "Fields" && <section><h2>Extracted fields</h2>{!rows.length && <Empty />}
            <FieldBrowser key={id} rows={rows} selected={selected} select={setSelected}
              actor={actor} refresh={refresh} fail={setError} query={fieldQuery} setQuery={setFieldQuery} /></section>}
          {tab === "Exceptions" && <IssueConsole key={id} rows={rows} actor={actor} refresh={refresh} fail={setError} />}
          {tab === "Metrics & policy" && <section><h2>Calculated metrics</h2>{!rows.length && <Empty />}
            {rows.map(r => <article key={r.id}><strong>{readable(r.formula_id)} · {r.period_label}</strong>
              <p>{r.result ?? "Blocked"} {r.unit} <Badge>{r.status}</Badge></p><small>{r.formula_text}</small></article>)}
            <h2>Policy checks</h2>{!extra.length && <Empty />}{extra.map(r => <article key={r.id}>
              <strong>{readable(r.rule_id)}</strong> <Badge>{r.status}</Badge><p>{r.reason}</p>
              <small>{r.clause_ref} · page {r.policy_page}</small></article>)}</section>}
          {tab === "Review" && info && <Review key={id + ":" + revision} id={id} actor={actor} caseInfo={info} refresh={refresh} fail={setError} onRegenerate={startRegeneration} regenerating={runActive} />}
          {tab === "Outputs" && <OutputsPanel key={id + ":" + revision} rows={rows} />}
          {tab === "History" && <section><h2>Review history</h2><h3>Versions</h3>
            <Versions id={id} />{!rows.length && <Empty />}{rows.map(r => <article key={r.sequence}><strong>{readable(r.action)}</strong>
              <p>{r.actor} · version {r.version} · {r.created_at}</p>{r.reason && <p>{r.reason}</p>}</article>)}</section>}
        </>}
      </>}
        </main>
      </div>
    </div>
    {creating && <CreateDialog cases={cases} done={x => { choose(x); refresh(); }} close={() => setCreating(false)} fail={setError} choose={choose} />}
  </div>;
}
function OutputsPanel({ rows }) {
  const versions = [...new Set(rows.map(r => r.version_no))].sort((a, b) => b - a);
  const [selected, setSelected] = useState(null);
  const version = selected ?? versions[0];
  const current = rows.filter(r => r.version_no === version);
  const latest = new Map(current.map(r => [r.output_type, r]));
  const earlier = current.filter(r => latest.get(r.output_type)?.id !== r.id);
  const link = r => <article key={r.id}><strong>{r.output_type} · version {r.version_no}</strong>
    {r.partial && <Badge>Partial</Badge>} <a href={apiUrl("/outputs/" + r.id + "/download")}>Download</a></article>;
  return <section><h2>Generated outputs</h2>{!versions.length ? <Empty /> : <>
    <label>Appraisal version<select value={version} onChange={e => setSelected(Number(e.target.value))}>
      {versions.map(v => <option key={v} value={v}>Version {v}{v === versions[0] ? " · latest outputs" : ""}</option>)}
    </select></label>
    {[...latest.values()].map(link)}
    {earlier.length > 0 && <details><summary>Earlier files for this version</summary>{earlier.map(link)}</details>}
  </>}</section>;
}

function Versions({ id }) {
  const [versions, setVersions] = useState([]);
  useEffect(() => { let live = true; request("/cases/" + id + "/versions").then(x => live && setVersions(x)).catch(() => {});
    return () => { live = false; }; }, [id]);
  return versions.map(v => <p key={v.version_no}>Version {v.version_no} · {v.created_by} · {v.reason} {v.locked && <Badge>Locked</Badge>}</p>);
}

function PolicyConfirmation({ id, actor, context, refresh, fail, disabled }) {
  const [confirmed, setConfirmed] = useState(false);
  const [note, setNote] = useState("");
  async function submit(e) {
    e.preventDefault();
    if (!context?.policy_hash || disabled || !confirmed || !validReason(note) || !actor.trim()) return;
    try {
      await send("/cases/" + id + "/inputs", { reviewer: actor, inputs: {
        policy_version_confirmed: { unit: "boolean", value: {
          confirmed: true, policy_hash: context.policy_hash, review_note: note } } } }, "PUT");
      refresh();
    } catch (err) { fail(err.message); }
  }
  return <details><summary>Policy version confirmation</summary>
    <p>Policy status: <strong>{context?.policy_status || "Loading"}</strong>. Compare the policy rules and thresholds with the current approved policy before recording confirmation.</p>
    <p className="muted">If you cannot verify the policy version, leave this unchecked and refer it to the policy owner.</p>
    <form className="stack" onSubmit={submit}>
      <label className="check"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />
        I have reviewed this policy version for this case.</label>
      <Reason value={note} onChange={setNote} />
      {!actor.trim() && <p className="form-hint" role="status">Enter your reviewer name above to continue.</p>}
      {!confirmed && <p className="form-hint">Tick the confirmation after reviewing the policy.</p>}
      {confirmed && !validReason(note) && <p className="form-hint">Enter a reason of at least 10 characters.</p>}
      {!context?.policy_hash && <p className="form-hint">Policy details are loading. Refresh if they do not appear.</p>}
      {disabled && <p className="form-hint">This appraisal version is locked. Regenerate a new version to edit.</p>}
      <button disabled={disabled || !context?.policy_hash || !confirmed || !validReason(note) || !actor.trim()}>Record confirmation</button>
    </form></details>;
}
const inputHelp = {
  proposed_amount: "The proposed investment amount approved for appraisal, in INR crore.",
  net_worth: "The applicable institution net worth for policy checks, in INR crore.",
  paid_up_capital_and_reserves: "The applicable capital and reserves denominator, in INR crore.",
  annual_ipo_envelope: "The approved annual IPO limit, in INR crore.",
  annual_utilised: "The amount already utilised against the annual IPO limit, in INR crore.",
  current_exposure: "Dated capital-market exposure for the capital-market ceiling, in INR crore.",
  internal_mainboard_exposure: "Existing internal Mainboard exposure only, excluding tentative pipeline unless policy requires it.",
  internal_sme_exposure: "Existing internal SME exposure only.",
  regulatory_equity_exposure: "Existing regulatory equity exposure for the applicable equity ceiling.",

  oversubscription_multiples: "A documented subscription multiple. Use an approved snapshot where required."
};
const inputOptions = {
  proposed_amount: "INR crore", net_worth: "INR crore", paid_up_capital_and_reserves: "INR crore",
  annual_ipo_envelope: "INR crore", annual_utilised: "INR crore", current_exposure: "INR crore",
  internal_mainboard_exposure: "INR crore", internal_sme_exposure: "INR crore",
  regulatory_equity_exposure: "INR crore", oversubscription_multiples: "multiple",
  expected_oversubscription_low: "multiple", expected_oversubscription_high: "multiple",
  bid_margin_pct: "percent", fd_placement_pct: "percent", current_account_pct: "percent",
  treps_rate: "percent", fd_rate: "percent", current_account_rate: "percent",
  funding_days: "days", current_account_days: "days", annualisation_days: "days"
};
function ReviewerInput({ id, actor, refresh, fail, disabled }) {
  const [key, setKey] = useState("proposed_amount");
  const [rows, setRows] = useState(null);
  const [value, setValue] = useState("");
  const [source, setSource] = useState("");
  const [asOf, setAsOf] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [verified, setVerified] = useState(false);
  const records = reviewerInputRecords(rows || []);
  const saved = records.values[key];
  const evidence = records.evidence[key];
  function loadSelection(next, list) {
    const data = reviewerInputRecords(list);
    const record = data.values[next];
    const proof = data.evidence[next];
    setKey(next);
    const raw = reviewerValue(record);
    setValue(raw.includes(",") ? "" : raw);
    setSource(proof?.source || "");
    setAsOf(proof?.as_of || "");
    setReason("");
    setVerified(false);
  }
  useEffect(() => {
    let live = true;
    setRows(null);
    request("/cases/" + id + "/inputs").then(list => {
      if (!live) return;
      setRows(list);
      loadSelection("proposed_amount", list);
    }).catch(err => live && fail(err.message));
    return () => { live = false; };
  }, [id]);
  async function submit(e) {
    e.preventDefault();
    if (disabled || saving || !actor.trim() || !source.trim() || !asOf || !validReason(reason) ||
        value.trim() === "" || !Number.isFinite(Number(value)) || Number(value) < 0) return;
    setSaving(true);
    try {
      const result = await send("/cases/" + id + "/inputs", { reviewer: actor,
        inputs: { [key]: { value: key === "oversubscription_multiples" ? [value] : value, unit: inputOptions[key] },
          input_evidence: { unit: "record", value: { [key]: { source, as_of: asOf, reason, verified } } } } }, "PUT");
      const updated = [...(rows || []), ...(result.inputs || [])];
      setRows(updated);
      loadSelection(key, updated);
      refresh();
    } catch (err) { fail(err.message); } finally { setSaving(false); }
  }
  return <details><summary>Enter a reviewer input</summary>
    {!rows ? <p>Loading saved inputs…</p> :
    <form className="stack" onSubmit={submit}>
    <p className="muted">Select any input to view its saved value or record an update.</p>
    <label>Input <select value={key} onChange={e => loadSelection(e.target.value, rows)}>
      {Object.keys(inputOptions).map(k => <option key={k} value={k}>
        {readable(k)}{records.values[k] ? " · Saved: " + reviewerValue(records.values[k]) : ""}
      </option>)}</select></label>
    {inputHelp[key] && <p>{inputHelp[key]}</p>}
    {saved && <div className="form-hint" role="status"><strong>Saved value: {reviewerValue(saved)} {saved.unit}</strong>
      <p>Source: {evidence?.source || "No evidence reference recorded"} · As of: {evidence?.as_of || "Not recorded"}</p>
      {evidence?.reason && <p>Previous reason: {evidence.reason}</p>}
    </div>}
    <label>{saved ? "Updated value" : "Value"} ({inputOptions[key]}) <input type="number" min="0" step="any" required value={value} onChange={e => { setValue(e.target.value); setVerified(false); }} /></label>
    {!actor.trim() && <p className="form-hint" role="status">Enter your reviewer name above to continue.</p>}
    <label>Evidence source<input required value={source} onChange={e => { setSource(e.target.value); setVerified(false); }} placeholder="Document and page or record reference" /></label>
    <label>As of date<input type="date" required value={asOf} onChange={e => { setAsOf(e.target.value); setVerified(false); }} /></label>
    <Reason value={reason} onChange={setReason} />
    <label className="check"><input type="checkbox" checked={verified} onChange={e => setVerified(e.target.checked)} />
      I checked this value against the evidence.</label>
    {disabled && <p className="form-hint">This appraisal version is locked. Regenerate a new version to edit.</p>}
    <button disabled={disabled || saving || !actor.trim() || !source.trim() || !asOf || !validReason(reason) || value.trim() === "" || !Number.isFinite(Number(value)) || Number(value) < 0}>
      {saving ? "Saving…" : saved ? "Save updated input and recompute" : "Save input and recompute"}</button>
  </form>}</details>;
}

function NarrativeSettings({ id, actor, refresh, fail, disabled }) {
  const [config, setConfig] = useState(null);
  const [enabled, setEnabled] = useState(false);
  const [consent, setConsent] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    let live = true;
    Promise.all([request("/narrative/config"), request("/cases/" + id + "/inputs")])
      .then(([cfg, inputs]) => {
        if (!live) return;
        setConfig(cfg);
        const last = inputs.filter(x => x.input_key === "ai_narrative_enabled").at(-1);
        setEnabled(last?.value_json === true);
      }).catch(e => live && fail(e.message));
    return () => { live = false; };
  }, [id]);
  async function save(e) {
    e.preventDefault();
    if (!actor.trim() || (enabled && !consent) || saving) return;
    setSaving(true);
    try {
      await send("/cases/" + id + "/inputs", { reviewer: actor,
        inputs: { ai_narrative_enabled: { value: enabled, unit: "boolean" } } }, "PUT");
      refresh();
    } catch (err) { fail(err.message); } finally { setSaving(false); }
  }
  return <details><summary>AI narrative settings</summary>
    <p>Optional draft prose for the executive summary and company sections. Public RHP facts are sent to OpenAI when a note is generated. Review all prose before use.</p>
    {config && !config.configured && <p>Set OPENAI_API_KEY in the project .env and restart the backend to enable this option.</p>}
    {config?.configured && <form className="stack" onSubmit={save}>
      <p>Model · {config.model}</p>
      <label className="check"><input type="checkbox" checked={enabled} onChange={e => { setEnabled(e.target.checked); setConsent(false); }} /> Use AI draft narrative for this case</label>
      {enabled && <label className="check"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} /> I agree to send eligible public RHP facts to OpenAI.</label>}
      <button disabled={disabled || saving || !actor.trim() || (enabled && !consent)}>Save narrative preference</button>
      <p>Regenerate the note to apply the saved preference.</p>
    </form>}
  </details>;
}

function TransactionReview({ id, actor, refresh, fail, disabled }) {
  const [purpose, setPurpose] = useState("");
  const [amountBasis, setAmountBasis] = useState("");
  const [reason, setReason] = useState("");
  const [outcome, setOutcome] = useState("");
  const [rationale, setRationale] = useState("");
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [conditions, setConditions] = useState("");
  const [stopLoss, setStopLoss] = useState("");
  async function save(key, value) {
    if (disabled || !actor.trim()) return;
    try { await send("/cases/" + id + "/inputs", { reviewer: actor,
      inputs: { [key]: { unit: "record", value } } }, "PUT"); refresh(); }
    catch (err) { fail(err.message); }
  }
  return <details><summary>Transaction purpose and recommendation</summary>
    <p>Clarify whether the appraisal concerns a proposed issue, a retrospective review or a holding.</p>
    <form className="stack" onSubmit={e => { e.preventDefault(); save("transaction_review", { purpose, amount_basis: amountBasis, reason }); }}>
      <label>Transaction purpose<select required value={purpose} onChange={e => setPurpose(e.target.value)}>
        <option value="">Select purpose</option><option value="PRE_ISSUE_PROPOSAL">Pre-issue proposal</option>
        <option value="RETROSPECTIVE">Retrospective review</option><option value="POST_LISTING_HOLDING">Post-listing holding</option>
      </select></label>
      <label>Amount basis<select required value={amountBasis} onChange={e => setAmountBasis(e.target.value)}>
        <option value="">Select amount basis</option>
        <option value="APPLICATION">Application amount</option>
        <option value="EXPECTED_ALLOTMENT">Expected allotment</option>
        <option value="FINAL_EXPOSURE">Final exposure</option>
      </select></label>
      <Reason value={reason} onChange={setReason} />
      <button disabled={disabled || !actor.trim() || !purpose || !amountBasis || !validReason(reason)}>Save transaction context</button>
    </form>
    <form className="stack" onSubmit={e => { e.preventDefault(); save("reviewer_recommendation",
      { outcome, rationale, quantity, max_price: price, conditions, stop_loss: stopLoss }); }}>
      <label>Reviewer recommendation<select required value={outcome} onChange={e => setOutcome(e.target.value)}>
        <option value="">Select outcome</option><option value="PROPOSE">Propose for consideration</option>
        <option value="DEFER">Defer</option><option value="DO_NOT_PROPOSE">Do not propose</option>
      </select></label>
      <label>Rationale<textarea required value={rationale} onChange={e => setRationale(e.target.value)} /></label>
      <label>Proposed shares<input type="number" min="1" step="1" required={outcome === "PROPOSE"} value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
      <label>Maximum price per share (INR)<input type="number" min="0.01" step="any" required={outcome === "PROPOSE"} value={price} onChange={e => setPrice(e.target.value)} /></label>
      <label>Conditions<textarea required={outcome === "PROPOSE"} value={conditions} onChange={e => setConditions(e.target.value)} /></label>
      <label>Stop-loss proposal<textarea required={outcome === "PROPOSE"} value={stopLoss} onChange={e => setStopLoss(e.target.value)} /></label>
      <button disabled={disabled || !actor.trim() || !outcome || !validReason(rationale)}>Save reviewer recommendation</button>
    </form>
  </details>;
}
