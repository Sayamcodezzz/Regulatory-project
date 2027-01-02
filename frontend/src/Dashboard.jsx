import React, {useEffect, useState} from "react";
import {Files, ShieldAlert, UserRoundSearch, ArrowUpRight, ArrowRight, ChevronRight,
  CalendarDays, FileText, Tag, Mail, RefreshCw, ClipboardList} from "lucide-react";

export const types = {
  CSR_SYNOPSIS: ["CSR synopsis", FileText, "ICH E3"],
  LABEL_SECTION: ["Selected label section", Tag, "FDA · US"],
  ADMINISTRATIVE_DOCUMENT: ["Cover letter / summary", Mail, "Layout reference"]
};

export async function getData(url, token) {
  const res = await fetch("/api/"+url, {cache:"no-store",headers:token ? {"x-admin-token":token} : {}});
  if (!res.ok) throw new Error(res.status===403 ? "Check your reviewer token." :
    res.status===404 ? "Review not found." : "Could not load this view. Check the API connection.");
  return res.json();
}

function useData(url, key) {
  const [data,setData] = useState(null);
  const [error,setError] = useState("");
  useEffect(()=>{
    let active=true;
    setError(""); setData(null);
    getData(url).then(d=>{if(active) setData(d)}).catch(e=>{if(active) setError(e.message)});
    return ()=>{ active=false };
  },[url,key]);
  return [data,error];
}

function RiskChart({data}) {
  const [period,setPeriod]=useState("type");
  const byType=period==="type";
  const rows=byType ? Object.entries(types).map(([key,[name]])=>({
    label:name.split(" /")[0].replace("Selected label section","Label section"),
    total:0,pending:0,...data.breakdown[key]
  })) : data.trend.slice(-Number(period)).map(d=>({...d,label:new Date(d.date+"T00:00Z")
    .toLocaleDateString("en-GB",{day:"numeric",month:"short",timeZone:"UTC"})}));
  const step=Math.max(1,Math.ceil(Math.max(...rows.map(r=>r.total))/4));
  return <section className="card graph">
    <div className="row"><h3>Risk overview</h3>
      <select aria-label="Risk chart grouping" value={period} onChange={e=>setPeriod(e.target.value)}>
        <option value="type">By document type</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option>
      </select>
    </div>
    <div className="legend"><span><i/>Total risks</span><span><i className="amber"/>Needs review</span></div>
    <div className="plot">
      {[4,3,2,1,0].map(t=><div className="gridline" style={{bottom:t*25+"%"}} key={t}><span>{t*step}</span></div>)}
      {rows.map((r,i)=><div key={r.label} className="pair" tabIndex={0}
        aria-label={r.label+", "+r.total+" risks, "+r.pending+" pending"}>
        {["total","pending"].map(k=><div key={k} className={"bar "+k} style={{height:100*r[k]/(step*4)+"%"}}>
          {byType && <b>{r[k]}</b>}</div>)}
        <small>{period!=="30" || i%6===2 ? r.label : ""}</small>
        <div className="tip">{r.label}<br/>{r.total} total · {r.pending} open</div>
      </div>)}
    </div>
    {!byType && <small>Grouped by upload date in UTC</small>}
  </section>
}

function Breakdown({data:d}) {
  const groups=[["Scientific flags",d.scientific,"#4c61ee"],["Evidence gaps",d.evidence,"#18aa99"],["Reviewer follow-ups",d.follow_up,"#f5a344"]];
  const a=100*d.scientific/(d.total||1), b=a+100*d.evidence/(d.total||1);
  return <section className="card breakdown"><h3>Risk breakdown</h3>
    <div className="ring" style={{background:d.total ?
      "conic-gradient(#4c61ee 0 "+a+"%,#18aa99 "+a+"% "+b+"%,#f5a344 "+b+"% 100%)" : "#e8edf5"}}>
      <div><strong>{d.total}</strong><small>Total risks</small></div>
    </div>
    {groups.map(([name,n,color])=><div className="row category" key={name}>
      <span><i style={{background:color}}/>{name}</span><b>{n}</b></div>)}
  </section>
}

export function Activity({compact=false, pending=false, go, open, revision}) {
  const [offset,setOffset]=useState(0);
  const [data,error]=useData("activity?pending="+pending+"&offset="+offset,revision);
  return <section className="card activity">
    <div className="row"><h3>{compact?"Recent documents":pending?"Needs human review":"All documents"}</h3>
      {compact && <button className="link" onClick={()=>go("documents")}>View all <ArrowRight size={15}/></button>}
    </div>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <p>Loading documents…</p>}
    {data && !data.reviews.length && <div className="empty"><ClipboardList/><p>{pending?"No documents awaiting risk review.":"No documents here yet."}</p></div>}
    {!!data?.reviews.length && <div className="scroll"><table>
      <thead><tr><th>Document</th><th>Uploaded</th><th>Risks</th><th>Review status</th><th/></tr></thead>
      <tbody>{data.reviews.slice(0,compact?5:8).map(r=>{
        const [label,Icon]=types[r.document_type] || ["Document",FileText];
        return <tr key={r.id} onClick={()=>open(r.id)}>
          <td><button className="doclink"><span className={"fileicon "+r.document_type}><Icon size={18}/></span>
            <span>{label}<small>#{r.id.slice(0,8).toUpperCase()}</small></span></button></td>
          <td>{new Date(r.created_at).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric"})}</td>
          <td>{r.total}</td><td><span className={"pill "+(r.pending?"waiting":r.status==="NOT_VERIFIABLE"?"unknown":"clear")}>
            {r.pending ? r.pending+" pending" : r.status==="NOT_VERIFIABLE" ? "Unverified" : r.total?"Reviewed":"No flags"}</span></td>
          <td><ChevronRight size={16}/></td>
        </tr>})}</tbody>
    </table></div>}
    {!compact && (offset>0 || data?.more) && <div className="row pages"><button disabled={!offset} onClick={()=>setOffset(offset-8)}>Previous</button>
      <span>Page {offset/8+1}</span><button disabled={!data?.more} onClick={()=>setOffset(offset+8)}>Next</button></div>}
  </section>
}

export function Dashboard({revision,refresh,go,open}) {
  const [d,error]=useData("dashboard?days=30",revision);
  return <>
    <div className="row time"><span><CalendarDays size={15}/> All time</span>
      <button className="link" onClick={refresh}><RefreshCw size={14}/>Refresh</button></div>
    {error && <p role="alert">{error}</p>}
    {!d && !error && <p>Loading dashboard…</p>}
    {d && <>
      <div className="stats">{[
        [Files,"Documents uploaded",d.documents,"All submitted reviews","documents"],
        [ShieldAlert,"Total risks",d.total,"Includes closed findings","documents"],
        [UserRoundSearch,"Needs human review",d.pending,"Open risks and follow-ups","queue"]
      ].map(([Icon,label,n,sub,path])=><button key={label} className="card stat" onClick={()=>go(path)}>
        <span className="icon"><Icon size={22}/></span><span>{label}<strong>{n.toLocaleString()}</strong><small>{sub}</small></span>
        <ArrowUpRight size={17}/></button>)}</div>
      <div className="graphs"><RiskChart data={d}/><Breakdown data={d}/></div>
    </>}
    <Activity compact go={go} open={open} revision={revision}/>
  </>
}
