import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { Layout, Decision, ReportDownload } from "./Findings";

const types = [
  ["CSR_SYNOPSIS", "CSR Synopsis"],
  ["LABEL_SECTION", "Selected Label Section"],
  ["ADMINISTRATIVE_DOCUMENT", "Cover Letter / Administrative Summary"],
];

function App() {
  const [type, setType] = useState(types[0][0]);
  const [jurisdiction, setJurisdiction] = useState("GLOBAL");
  const [labelFormat, setLabelFormat] = useState("UNKNOWN");
  const [selectedSection, setSelectedSection] = useState("");
  const [letterSubtype, setLetterSubtype] = useState("COMPANY_COVER_LETTER");
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("review");
  const [guidelines, setGuidelines] = useState([]);
  const [adminToken, setAdminToken] = useState("");
  const [sourceFile, setSourceFile] = useState(null);
  const [sourceTitle, setSourceTitle] = useState("ICH E3");
  const [sourceVersion, setSourceVersion] = useState("1995");
  const [sourceAuthority, setSourceAuthority] = useState("ICH");
  const [adminError, setAdminError] = useState("");
  const [adminMessage, setAdminMessage] = useState("");

  async function loadGuidelines() {
    try {
      const r = await fetch("/api/guidelines");
      if (r.ok) setGuidelines(await r.json());
    } catch (_) { setAdminError("Guideline index unavailable."); }
  }
  useEffect(() => { loadGuidelines(); }, []);

  async function review(e) {
    e.preventDefault(); setBusy(true); setError(""); setResult(null);
    const form = new FormData();
    form.append("document_type", type);
    form.append("jurisdiction", jurisdiction);
    form.append("label_format", labelFormat);
    form.append("selected_section", selectedSection);
    form.append("letter_subtype", letterSubtype);
    form.append("file", file);
    const source = e.currentTarget.elements.supporting_file.files[0];
    if (source) form.append("supporting_file", source);
    try {
      const r = await fetch("/api/reviews", { method: "POST", body: form });
      const v = await r.json();
      if (!r.ok) throw new Error(typeof v.detail === "string" ? v.detail : "Review failed");
      setResult(v);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function ingest(e) {
    e.preventDefault(); setAdminError(""); setAdminMessage("");
    const form = new FormData();
    form.append("document_type", type);
    form.append("jurisdiction", jurisdiction);
    form.append("title", sourceTitle);
    form.append("version", sourceVersion);
    form.append("authority", sourceAuthority);
    form.append("file", sourceFile);
    try {
      const r = await fetch("/api/guidelines", { method: "POST", headers: { "x-admin-token": adminToken }, body: form });
      const v = await r.json();
      if (!r.ok) throw new Error(typeof v.detail === "string" ? v.detail : "Indexing failed");
      setAdminMessage("Indexed " + v.chunks + " chunks; guideline is pending regulatory expert approval.");
      loadGuidelines();
    } catch (e) { setAdminError(e.message); }
  }
  async function activate(id) {
    setAdminError(""); setAdminMessage("");
    try {
      const r = await fetch("/api/guidelines/" + encodeURIComponent(id) + "/approve", { method: "POST", headers: { "x-admin-token": adminToken } });
      const v = await r.json();
      if (!r.ok) throw new Error(typeof v.detail === "string" ? v.detail : "Activation failed");
      setAdminMessage("Source activated; document regulatory expert approval separately.");
      loadGuidelines();
    } catch (e) { setAdminError(e.message); }
  }
  function chooseType(next) {
    setType(next);
    setJurisdiction(next === "LABEL_SECTION" ? "US" : "GLOBAL");
    setSourceAuthority(next === "LABEL_SECTION" ? "FDA" : "ICH");
    setSourceTitle(next === "LABEL_SECTION" ? "" : "ICH E3");
    setSourceVersion(next === "LABEL_SECTION" ? "" : "1995");
  }

  async function reopen(e) {
    e.preventDefault();
    const id = new FormData(e.currentTarget).get("id").trim();
    setBusy(true); setError(""); setResult(null);
    try {
      const response = await fetch("/api/reviews/" + encodeURIComponent(id), {headers: {"x-admin-token": adminToken}});
      if (!response.ok) throw new Error("Could not retrieve review.");
      setResult(await response.json());
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <main>
    <header><span className="mark">✦</span><div><h1>RegulaCheck AI</h1><p>Evidence-grounded pharmaceutical document review</p></div></header>
    <section className="intro"><span className="eyebrow">EARLY RAG PROTOTYPE · HUMAN REVIEW REQUIRED</span><h2>Analyze regulatory documents against the right guideline.</h2><p>Three isolated document categories. Uploaded PDFs are never considered official requirements.</p></section>
    <nav className="tabs"><button type="button" className={tab === "review" ? "active" : ""} onClick={() => setTab("review")}>Document review</button><button type="button" className={tab === "sources" ? "active" : ""} onClick={() => setTab("sources")}>Guideline sources</button></nav>
    {tab === "review" ? <>
      <form className="panel" onSubmit={review}>
        <h3>New preliminary review</h3>
        <label htmlFor="type">Document category</label>
        <select id="type" value={type} onChange={e => chooseType(e.target.value)}>{types.map(([id, name]) => <option value={id} key={id}>{name}</option>)}</select>
        <label htmlFor="region">Jurisdiction</label>
        <input id="region" value={jurisdiction} onChange={e => setJurisdiction(e.target.value)} required />
        {type === "LABEL_SECTION" && <>
          <label htmlFor="format">FDA labeling format / applicability</label>
          <select id="format" value={labelFormat} onChange={e => setLabelFormat(e.target.value)}><option value="UNKNOWN">Not yet established</option><option value="PLR">PLR (21 CFR 201.56(d) / 201.57)</option><option value="LEGACY">Older format (21 CFR 201.56(e) / 201.80)</option></select>
          <label htmlFor="section">Selected labeling section</label>
          <input id="section" placeholder="e.g., Warnings and Precautions" value={selectedSection} onChange={e => setSelectedSection(e.target.value)} />
          <p className="hint">Establish the applicable regulation before choosing a format. A selected section must not be assessed as an entire label.</p>
        </>}
        {type === "ADMINISTRATIVE_DOCUMENT" && <>
          <label htmlFor="letterSubtype">Letter type</label>
          <select id="letterSubtype" value={letterSubtype} onChange={e => setLetterSubtype(e.target.value)}>
            <option value="COMPANY_COVER_LETTER">Company cover letter (adapt reference layout)</option>
            <option value="FDA_APPROVAL_LETTER">FDA-issued approval letter (reference-style comparison)</option>
          </select>
          <p className="hint">The provided COVER WATER example is an FDA approval letter, not an applicant's cover letter. Layout checks are advisory, not legal requirements.</p>
        </>}
        <label htmlFor="pdf">PDF document</label>
        <input id="pdf" type="file" accept=".pdf,application/pdf" onChange={e => setFile(e.target.files?.[0] || null)} required/>
        <label htmlFor="support">Supporting clinical PDF (optional)</label>
        <input key={type} id="support" name="supporting_file" type="file" accept=".pdf,application/pdf"/>
        <p className="hint">Choose a verified source for the same product, population and study. Excerpts may be saved with the review. This file stays outside the guideline collection.</p>
        <button disabled={!file || busy}>{busy ? "Retrieving supporting passages…" : "Start preliminary RAG review"}</button>
      </form>
      <details className="panel" open={!!result}>
        <summary>Reviewer tools</summary>
        <label>Administrator token to reopen reviews and save decisions<input type="password" autoComplete="off" value={adminToken} onChange={e => setAdminToken(e.target.value)}/></label>
        <form onSubmit={reopen}>
          <label>Review ID<input name="id" required /></label>
          <button disabled={busy || !adminToken}>Reopen review</button>
        </form>
        <p>Reopening requires the administrator token. Keep sensitive information out of this prototype.</p>
      </details>
      {error && <section className="error" role="alert">{error}</section>}
      {result && <section className="panel results" aria-live="polite">
        <h3>Review {result.id}</h3>
        <ReportDownload key={result.id} review={result} token={adminToken}/>
        <div className="meta">Pages: {result.page_count} · Review: {result.review_status} · Source status: {result.guideline_status}{result.review_method === "REFERENCE_TEMPLATE" ? " · Template comparison" : ""}</div>
        <p className="warning">{result.warning}</p>
        <p><strong>Scientific flags · {result.findings.filter(f => f.rule_id.startsWith("SCI-")).length}</strong> · Checks include aligned n (%) cells, simple statistical summaries, event counts and abbreviations defined in the submitted text. Verify scope, clinical meaning and OCR against the original pages.</p>
        {result.findings.map(f => <article className="finding" key={result.id + f.rule_id}>
          <div className="findingtop"><strong>{f.section}</strong><span className={f.status === "NEEDS_HUMAN_REVIEW" ? "present" : "missing"}>{f.status}</span></div>
          <small>{f.rule_id} {f.validation}{f.reference_template ? " · Reference: " + f.reference_template.name + ", page " + f.reference_template.page : ""}</small><p>{f.message}</p>
          {f.layout && <Layout layout={f.layout}/>}
          {f.ai_assessment && <p><strong>Optional AI interpretation:</strong> {f.ai_assessment.explanation}<br/><strong>Suggested reviewer action:</strong> {f.ai_assessment.recommendation}</p>}
          {f.document_evidence?.map((ev, i) => <blockquote key={i}><strong>Document — page {ev.page}{ev.extraction === "OCR" ? " · OCR (verify image)" : ""}</strong><br/>{ev.content}</blockquote>)}
          {f.supporting_evidence?.map((ev, i) => <blockquote key={i}><strong>Supporting evidence · {ev.filename} · page {ev.page}</strong><br/>{ev.content}<br/><small>SHA-256 {ev.sha256.slice(0,12)}…</small></blockquote>)}
          {f.guideline_evidence?.map((ev, i) => <blockquote key={i}><strong>{ev.title} v{ev.version} — page {ev.page}</strong><br/>{ev.content}</blockquote>)}
          <Decision finding={f} id={result.id} token={adminToken}/>
        </article>)}
      </section>}
    </> : <section className="panel">
      <h3>Regulatory guideline collection</h3>
      <p className="hint">Developer-only administration. Ingest official PDF guidance, then obtain domain-expert approval before activation.</p>
      {guidelines.length === 0 ? <p>No regulatory guidelines indexed yet.</p> : guidelines.map(g => <div className="source" key={g.id}><div><strong>{g.title}</strong><br/><small>{g.document_type} · {g.jurisdiction} · {g.version} · {g.approved ? "ACTIVE" : "PENDING"}</small></div>{!g.approved && <button onClick={() => activate(g.id)} type="button">Activate</button>}</div>)}
      <form onSubmit={ingest}>
        <label htmlFor="token">Administrator token</label><input id="token" type="password" autoComplete="off" value={adminToken} onChange={e => setAdminToken(e.target.value)} required />
        <label htmlFor="sourceType">Document category</label><select id="sourceType" value={type} onChange={e => chooseType(e.target.value)}>{types.map(([id, name]) => <option value={id} key={id}>{name}</option>)}</select>
        <label htmlFor="title">Guideline title</label><input id="title" value={sourceTitle} onChange={e => setSourceTitle(e.target.value)} required />
        <label htmlFor="version">Version</label><input id="version" value={sourceVersion} onChange={e => setSourceVersion(e.target.value)} required />
        <label htmlFor="authority">Authority</label><input id="authority" value={sourceAuthority} onChange={e => setSourceAuthority(e.target.value)} required />
        <label htmlFor="guideline-region">Jurisdiction</label><input id="guideline-region" value={jurisdiction} onChange={e => setJurisdiction(e.target.value)} required />
        <label htmlFor="sourcePdf">Official guideline PDF</label><input id="sourcePdf" type="file" accept=".pdf,application/pdf" onChange={e => setSourceFile(e.target.files?.[0] || null)} required/>
        {type === "ADMINISTRATIVE_DOCUMENT" && <p>Cover letters use the built-in advisory layout only.</p>}
        <button disabled={!sourceFile || type === "ADMINISTRATIVE_DOCUMENT"}>Index guideline</button>
      </form>
      {adminError && <p className="error" role="alert">{adminError}</p>}
      {adminMessage && <p className="success">{adminMessage}</p>}
    </section>}
    <footer>Prototype only. Do not upload confidential clinical data until authentication, security and retention controls are implemented.</footer>
  </main>;
}
createRoot(document.getElementById("root")).render(<App />);
