import React, { useState } from "react";

export function Layout({ layout }) {
  return <div>
    <div style={{ display: "flex", gap: 18 }}>
      {["reference", "document"].map(key => <div key={key} style={{ width: "45%", maxWidth: 220 }}>
        <strong>{key === "reference" ? "Reference" : "Uploaded"} · p. 1</strong>
        <svg viewBox="0 0 100 125" width="100%" role="img" aria-label={key + " text blocks"}>
          <rect x=".5" y=".5" width="99" height="124" fill="white" stroke="#bac9d3"/>
          {layout[key].map(([x,y,r,b], i) => <rect key={i} x={x} y={y*1.25}
            width={r-x} height={(b-y)*1.25} fill={key === "reference" ? "#4570a4" : "#087666"} opacity=".72"/>)}
        </svg>
      </div>)}
    </div>
    <p>Margin changes in percentage points of page width or height. Positive means more space.</p>
    <strong>{Object.entries(layout.margin_delta).map(([k,v]) => k + " " + (v > 0 ? "+" : "") + v).join(" · ")}</strong>
    {layout.truncated && <p>Preview limited to 150 blocks.</p>}
  </div>;
}

export function Decision({ finding, id, token }) {
  const [history, setHistory] = useState(finding.history || []);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  async function save(event) {
    event.preventDefault();
    const form = event.currentTarget;
    setSaving(true);
    setError("");
    try {
      const response = await fetch("/api/reviews/" + encodeURIComponent(id) + "/findings/" +
        encodeURIComponent(finding.rule_id) + "/decisions", {
        method: "POST", headers: {"Content-Type":"application/json", "x-admin-token": token},
        body: JSON.stringify(Object.fromEntries(new FormData(form)))
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check your note.");
      setHistory(previous => [...previous, data]);
      form.reset();
    } catch (e) { setError(e.message); }
    finally { setSaving(false); }
  }
  return <details>
    <summary>Reviewer decisions · {history.at(-1)?.decision || "Open"}</summary>
    {history.map((row, i) => <p key={i}><strong>{row.decision}</strong> · {row.created_at}<br/>{row.note}</p>)}
    <form onSubmit={save}>
      <label>Decision<select name="decision">
        <option value="FOLLOW_UP">Follow up</option>
        <option value="ACKNOWLEDGED">Acknowledge</option>
        <option value="DISMISSED">Dismiss</option>
      </select></label>
      <label>Reason<input name="note" required maxLength={2000} pattern=".*\S.*"/></label>
      <button disabled={saving || !token}>Save decision</button>
      {error && <p role="alert">{error}</p>}
    </form>
  </details>;
}
