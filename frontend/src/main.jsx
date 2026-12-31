import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const types = [
  ["CSR_SYNOPSIS", "CSR Synopsis", "ICH E3 – initial evidence prompts"],
  ["LABEL_SECTION", "Selected Label Section", "Guidelines not supplied"],
  ["ADMINISTRATIVE_DOCUMENT", "Cover Letter / Administrative Summary", "Guidelines not supplied"]
];
function App() {
  const [type, setType] = useState(types[0][0]);
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function review(e) {
    e.preventDefault();
    setError(""); setResult(null); setBusy(true);
    const body = new FormData(); body.append("document_type", type); body.append("file", file);
    try {
      const response = await fetch("/api/reviews", { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Analysis failed");
      setResult(data);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <main><header><span className="mark">✦</span><div><h1>RegulaCheck AI</h1><p>Evidence-first regulatory document review</p></div></header>
    <section className="intro"><span className="eyebrow">PRELIMINARY REVIEW</span><h2>Review regulatory documents with traceable evidence.</h2>
      <p>Three document-specific pipelines. Human verification required for every assessment.</p></section>
    <form onSubmit={review} className="panel"><h3>New document review</h3><label htmlFor="kind">Document category</label>
      <select id="kind" value={type} onChange={e=>setType(e.target.value)}>{types.map(([id,title])=><option key={id} value={id}>{title}</option>)}</select>
      <p className="hint">{types.find(([id])=>id===type)?.[2]}</p>
      <label htmlFor="pdf">PDF document</label><input id="pdf" type="file" accept=".pdf,application/pdf" onChange={e=>setFile(e.target.files?.[0]||null)} required />
      <button disabled={busy||!file}>{busy ? "Extracting evidence…" : "Start preliminary review"}</button></form>
    {error && <section className="error" role="alert">{error}</section>}
    {result && <section className="panel results" aria-live="polite"><h3>Preliminary findings</h3><div className="meta">Pages: {result.page_count} · Status: {result.review_status} · Guidelines: {result.guideline_status}</div>
      <p className="warning">{result.warning}</p>{result.findings.map(f=><article key={f.rule_id} className="finding"><div className="findingtop"><strong>{f.section}</strong><span className={f.status==="PRESENT"?"present":"missing"}>{f.status}</span></div>
        <small>{f.rule_id} · {f.guideline} · {f.source_section}</small><p>{f.message}</p>{f.evidence && <blockquote>Page {f.evidence.page}: {f.evidence.excerpt}</blockquote>}</article>)}</section>}
    <footer>Not a regulatory compliance certification. Sample files do not establish legal requirements.</footer></main>;
}
createRoot(document.getElementById("root")).render(<App/>);
