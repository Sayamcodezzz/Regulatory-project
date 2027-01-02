import React, {useState, useEffect, useRef} from "react";
import {createRoot} from "react-dom/client";
import {LayoutDashboard, CloudUpload, Files, ClipboardCheck, ShieldCheck, Plus, ChevronRight,
  LockKeyhole, X, Menu, UserRound, BookOpenCheck, FileCheck2, ArrowLeft} from "lucide-react";
import {Dashboard, Activity, getData, types} from "./Dashboard";
import {Layout, Decision, ReportDownload} from "./Findings";
import "./style.css";

const nav = {
  dashboard:["Dashboard",LayoutDashboard,"Monitor document reviews and risk findings."],
  upload:["Upload documents",CloudUpload,"Select a document type and upload a PDF for review."],
  documents:["Documents",Files,"Browse submitted reviews and their risk counts."],
  queue:["Review queue",ClipboardCheck,"Documents with open risks or follow-up requests."],
  result:["Review results",FileCheck2,"Verify each finding against the source evidence."]
};

function Upload({complete}) {
  const [type,setType]=useState("CSR_SYNOPSIS");
  const [file,setFile]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [sources,setSources]=useState(null);
  useEffect(()=>{
    getData("document-types").then(setSources).catch(()=>setSources([]));
  },[]);
  const label=type==="LABEL_SECTION", letter=type==="ADMINISTRATIVE_DOCUMENT";
  const available=letter || sources?.some(s=>s.id===type && s.guideline_status==="APPROVED_AVAILABLE");
  function choose(f) {
    setError("");setFile(null);
    if (!f) return;
    if(!/\.pdf$/i.test(f.name) || f.size>15*1024*1024) return setError("Choose a PDF up to 15 MB.");
    setFile(f);
  }
  async function submit(event) {
    event.preventDefault();
    const data=new FormData(event.currentTarget);
    data.set("file",file); data.set("document_type",type); data.set("jurisdiction",label?"US":"GLOBAL");
    if (!data.get("supporting_file")?.name) data.delete("supporting_file");
    setBusy(true);setError("");
    try {
      const res=await fetch("/api/reviews",{method:"POST",body:data});
      const body=await res.json();
      if(!res.ok) throw new Error(typeof body.detail==="string"?body.detail:"Check your document and selected options.");
      complete({...body,filename:file.name});
    } catch(e){setError(e.message)}
    finally{setBusy(false)}
  }
  return <form className="card upload" onSubmit={submit}>
    <fieldset disabled={busy}>
      <h3>Document type</h3>
      <div className="typegrid">{Object.entries(types).map(([id,[name,Icon,source]])=>
        <button type="button" key={id} aria-pressed={type===id} onClick={()=>{setType(id);choose(null)}}>
          <Icon/>{name}<small>{source}</small></button>)}</div>
      {label && <div className="fields"><label>US labeling format<select name="label_format" required defaultValue="">
        <option value="" disabled>Choose format</option><option value="PLR">PLR</option><option value="LEGACY">Legacy</option>
      </select></label><label>Selected section<input name="selected_section" placeholder="Warnings and Precautions" required pattern=".*\S.*"/></label></div>}
      {letter && <label>Letter type<select name="letter_subtype"><option value="COMPANY_COVER_LETTER">Company cover letter</option>
        <option value="FDA_APPROVAL_LETTER">FDA approval letter</option></select></label>}
      {!available ? <p className="warning">{sources?"The fixed guideline index is unavailable. Check the private catalog installation.":"Checking guideline index…"}</p> :
      <p className="source"><BookOpenCheck size={18}/>{letter?"COVER WATER is a nonbinding layout example.":label?
        "Using the supplied FDA 21 CFR 201.56 excerpts for this section only.":"Using the supplied ICH E3 guideline for global CSR synopsis review."}</p>}
      <label className="drop" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();if(!busy) choose(e.dataTransfer.files[0])}}>
        <CloudUpload size={32}/><b>{file?file.name:"Drop a PDF here or click to browse"}</b>
        <small>{file?"Click to replace":"One PDF per review · Maximum 15 MB"}</small>
        <input key={type} id="pdf" type="file" accept="application/pdf,.pdf" onChange={e=>choose(e.target.files[0])}/>
      </label>
      <label>Supporting clinical PDF (optional)<input key={type} name="supporting_file" type="file" accept=".pdf,application/pdf"/></label>
      <p className="hint">Use a matching study or product reference for cross-checking. Supporting files stay outside the guideline collection.</p>
      <button disabled={!available || !file || busy}>{busy?"Reviewing document…":"Start document review"}<ChevronRight size={16}/></button>
      {error && <p role="alert">{error}</p>}
    </fieldset>
  </form>
}

function Results({result,adminToken,onSaved}) {
  return <section className="card results">
    <h3>{result.filename}</h3><p className="hint">Review ID · {result.id}</p>
        <ReportDownload key={result.id} review={result} token={adminToken}/>
        <div className="meta">Pages: {result.page_count} · Review: {result.review_status} · Source status: {result.guideline_status}{result.review_method === "REFERENCE_TEMPLATE" ? " · Template comparison" : ""}</div>
        <p className="warning">{result.warning}</p>
        <p><strong>Scientific flags · {result.findings.filter(f => f.rule_id.startsWith("SCI-")).length}</strong> · Checks include aligned n (%) cells, simple statistical summaries, event counts and abbreviations defined in the submitted text. Verify scope, clinical meaning and OCR against the original pages.</p>
        {result.findings.slice().sort((a,b)=>Number(b.rule_id.startsWith("SCI-"))-Number(a.rule_id.startsWith("SCI-"))).map(f => <article className="finding" key={result.id + f.rule_id}>
          <div className="findingtop"><strong>{f.section}</strong><span className={f.status === "NEEDS_HUMAN_REVIEW" ? "present" : "missing"}>{f.status}</span></div>
          <small>{f.rule_id} {f.validation}{f.reference_template ? " · Reference: " + f.reference_template.name + ", page " + f.reference_template.page : ""}</small><p>{f.message}</p>
          {f.layout && <Layout layout={f.layout}/>}
          {f.ai_assessment && <p><strong>Optional AI interpretation:</strong> {f.ai_assessment.explanation}<br/><strong>Suggested reviewer action:</strong> {f.ai_assessment.recommendation}</p>}
          {f.document_evidence?.map((ev, i) => <blockquote key={i}><strong>Document — page {ev.page}{ev.extraction === "OCR" ? " · OCR (verify image)" : ""}</strong><br/>{ev.content}</blockquote>)}
          {f.supporting_evidence?.map((ev, i) => <blockquote key={i}><strong>Supporting evidence · {ev.filename} · page {ev.page}</strong><br/>{ev.content}<br/><small>SHA-256 {ev.sha256.slice(0,12)}…</small></blockquote>)}
          {f.guideline_evidence?.map((ev, i) => <blockquote key={i}><strong>{ev.title} v{ev.version} — page {ev.page}</strong><br/>{ev.content}</blockquote>)}
          <Decision onSaved={onSaved} finding={f} id={result.id} token={adminToken}/>
        </article>)}
      </section>
}

function App() {
  const [page,setPage]=useState("dashboard");
  const [menu,setMenu]=useState(false);
  const [result,setResult]=useState(null);
  const [revision,setRevision]=useState(0);
  const [token,setToken]=useState("");
  const [requested,setRequested]=useState("");
  const [error,setError]=useState("");
  const dialog=useRef(null);
  const session=useRef(new Map());
  const refresh=()=>setRevision(v=>v+1);
  function go(to) {
    setPage(to); setMenu(false); setError(""); window.scrollTo(0,0); refresh();
  }
  function complete(item) {
    session.current.set(item.id,item);setResult(item);go("result");
  }
  function access(id="") {
    setRequested(id);setError("");dialog.current.showModal();
  }
  async function open(id,secret=token) {
    const cached=session.current.get(id);
    if(!secret) return cached ? complete(cached) : access(id);
    try {
      const saved=await getData("reviews/"+encodeURIComponent(id),secret);
      setToken(secret);dialog.current.close();complete({...saved,report_token:cached?.report_token});
    } catch(e){access(id);setError(e.message)}
  }
  function saved(rule,row){
    const updated={...result,findings:result.findings.map(f=>f.rule_id===rule?{...f,history:[...(f.history||[]),row]}:f)};
    setResult(updated);session.current.set(updated.id,updated);refresh();
  }
  useEffect(()=>{
    const focus=()=>{if(document.visibilityState==="visible") refresh()};
    document.addEventListener("visibilitychange",focus);
    return ()=>document.removeEventListener("visibilitychange",focus);
  },[]);
  return <div className="shell">
    {menu && <button className="overlay" aria-label="Close menu" onClick={()=>setMenu(false)}/>}
    <aside className={menu?"expanded":""}>
      <div className="brand"><ShieldCheck size={31}/>RegulaCheck<span>AI</span></div>
      <small>Workspace</small>
      <nav>{Object.entries(nav).filter(([k])=>k!=="result").map(([key,[name,Icon]])=>
        <button key={key} aria-current={key===page?"page":undefined} onClick={()=>go(key)}><Icon size={19}/>{name}</button>)}</nav>
      <div className="locked"><BookOpenCheck size={19}/><b>Fixed references</b>
        <p>ICH E3 · CSR</p><p>FDA excerpts · Label</p><p>Cover letter · Layout only</p></div>
    </aside>
    <div className="workspace"><header>
      <button className="link hamburger" aria-label="Menu" onClick={()=>setMenu(true)}><Menu/></button>
      <span className="crumb">Workspace <ChevronRight size={15}/></span><b>{nav[page][0]}</b>
      <button className="access" onClick={()=>access()}><UserRound size={17}/>Reviewer access</button>
    </header>
    <main>
      <div className="row title"><div><h1>{page==="dashboard"?"Review dashboard":nav[page][0]}</h1>
        <p>{nav[page][2]}</p></div>
        {page!=="upload" && <button onClick={()=>go("upload")}><Plus size={18}/>Upload document</button>}
      </div>
      {page==="dashboard" && <Dashboard {...{revision,refresh,go,open}}/>}
      {page==="upload" && <Upload complete={complete}/>}
      {["documents","queue"].includes(page) && <Activity key={page} pending={page==="queue"} {...{revision,go,open}}/>}
      {page==="result" && result && <><button className="link back" onClick={()=>go("dashboard")}><ArrowLeft size={16}/>Dashboard</button>
        <Results key={result.id} result={result} adminToken={token} onSaved={saved}/></>}
      <footer>Preliminary review only. Verify findings manually. Keep confidential patient data out of this prototype.</footer>
    </main></div>
    <dialog ref={dialog} onClose={()=>setError("")}>
      <div className="row"><h3>Reviewer access</h3><button className="link" aria-label="Close" onClick={()=>dialog.current.close()}><X/></button></div>
      <p>Use the administrator token to reopen a review and record decisions.</p>
      <form key={requested+token} onSubmit={e=>{
        e.preventDefault();const data=new FormData(e.currentTarget);
        const id=data.get("id").trim(), secret=data.get("token").trim();
        if(id) open(id,secret);
        else if(result && page==="result") open(result.id,secret);
        else {setToken(secret);dialog.current.close()}
      }}>
        <label>Reviewer token<input type="password" name="token" required defaultValue={token} autoComplete="off"/></label>
        <label>Review ID (optional)<input name="id" defaultValue={requested}/></label>
        {error && <p role="alert">{error}</p>}
        <button><LockKeyhole size={16}/>Continue</button>
        {token && <button type="button" className="link" onClick={()=>{setToken("");session.current.clear();setResult(null);dialog.current.close();go("dashboard")}}>Clear access</button>}
      </form>
    </dialog>
  </div>
}
createRoot(document.getElementById("root")).render(<App/>);
