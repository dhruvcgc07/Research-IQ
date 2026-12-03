import React, {useState} from "react";
import ReactMarkdown from "react-markdown";
import {Building2, Download, ArrowLeft, ArrowRight, BarChart3, ExternalLink} from "lucide-react";
import {AnnualChart, HorizontalChart, PartnerChart} from "./ReportCharts.jsx";
import "./adaptiveResearch.css";

const present = v => v != null && v !== "" && v !== "N/A";
const safe = u => typeof u === "string" && /^https?:\/\//i.test(u) ? u : undefined;
const compactMoney = v => typeof v === "string" ? v.replace(/\bUSD\s+(-?[\d,.]+)\s+million\b/g, (whole, amount) => { const n=Number(amount.replaceAll(",","")); return Number.isFinite(n)&&Math.abs(n)>=1000 ? (n<0?"−$":"$")+(Math.abs(n)/1000).toLocaleString("en-US",{maximumFractionDigits:2})+"B" : whole; }) : v;
const fmt = n => typeof n === "number" ? n.toLocaleString("en-US",{maximumFractionDigits:2}) : "—";
const validRows = (rows, field) => (rows || []).filter(r => Number.isFinite(r[field])).sort((a,b) => String(a.year).localeCompare(String(b.year)));
const last = rows => rows?.length ? rows[rows.length-1] : null;
const colors = ["#0ea5e9", "#10b981", "#a78bfa", "#f59e0b", "#fb7185", "#64748b"];
function counts(records, key) {
  const groups = new Map();
  for (const row of records || []) {
    const labels = [...new Set(key(row))];
    for (const label of labels) {
      if (!groups.has(label)) groups.set(label, new Set());
      groups.get(label).add(row.name.toLowerCase().trim());
    }
  }
  return [...groups].map(([name, names]) => ({name, count:names.size})).sort((a,b)=>b.count-a.count);
}
function Source({url, label="Source"}) {
  return safe(url) ? <a className="report-source text-xs text-blue-600 hover:underline inline-flex items-center gap-1" aria-label={label||"Open evidence source"} href={url} target="_blank" rel="noreferrer">{label}<ExternalLink size={11}/></a> : null;
}
function Card({title, children, className=""}) {
  return <section className={"research-section bg-white border border-slate-100 rounded-xl p-5 shadow-sm "+className}><h3 className="font-semibold text-slate-800 mb-3">{title}</h3>{children}</section>;
}
function CompanyMark({data}) {
  const [attempt,setAttempt] = useState(0);
  React.useEffect(()=>setAttempt(0),[data.company_logo,data.company_website]);
  const favicon=safe(data.company_website)?"https://www.google.com/s2/favicons?sz=128&domain_url="+encodeURIComponent(data.company_website):null;
  const images=[...new Set([safe(data.company_logo),favicon].filter(Boolean))];
  return <div className="w-14 h-14 bg-white rounded-xl border border-slate-200 flex items-center justify-center shrink-0 overflow-hidden">
    {images[attempt] ? <img className="w-11 h-11 object-contain" src={images[attempt]} alt={data.name+" logo"} onError={()=>setAttempt(n=>n+1)}/> : <Building2 className="text-slate-400" size={26}/>}
  </div>;
}
function Trend({rows,field,title,color}) {
  const records = validRows(rows,field);
  if(!records.length) return null;
  const currency = last(records)?.currency;
  const start = Number(records[0].year), end = Number(last(records).year);
  const chart = Number.isFinite(start)&&Number.isFinite(end)&&end-start<=20 ? Array.from({length:end-start+1},(_,i)=>records.find(r=>Number(r.year)===start+i)||{year:String(start+i),[field]:null}) : records;
  return <Card title={title}><p className="text-xs text-slate-500 mb-2">{currency==="dollar_unspecified" ? "Reported dollars, currency unspecified" : currency||"Reported currency"} millions · fiscal periods</p>
    {records.length>1 ? <AnnualChart rows={chart} field={field} line={field==="revenue"} color={color}/> : <p className="font-semibold text-2xl">{fmt(records[0][field])}</p>}
    <div className="flex flex-wrap gap-3 mt-3 text-xs text-slate-500">{records.map(r=><span key={r.year}>{r.year}: {fmt(r[field])} <Source url={r.source_url}/></span>)}</div>
  </Card>;
}
function RelationshipCards({records, kind}) {
  if(!records?.length) return null;
  const partners = kind === "Business collaborations";
  const chart = counts(records, r=>partners?[r.relationship_type||"Reported collaboration"]:r.segments?.length?r.segments:["Other reported market"]);
  return <Card title={kind}><div className="research-split grid grid-cols-1 xl:grid-cols-2 gap-5">{chart.length>1&&<div className="research-chart-block"><h4 className="text-sm font-semibold mb-2">{partners?"Partnership categories":"Competitor coverage by market"}</h4>{partners?<PartnerChart rows={chart} records={records}/>:<HorizontalChart rows={chart} field="count"/>}{partners&&<div className="space-y-1 text-xs">{chart.map((r,i)=><div key={r.name} className="flex gap-2 items-center"><span style={{background:colors[i%colors.length]}} className="inline-block h-3 w-3 rounded-sm shrink-0"/>{r.name}: <strong>{r.count}</strong></div>)}</div>}<p className="text-xs text-slate-500 mt-3">{partners?"Count of retrieved partner names per reported relationship type. Not market share.":"Count of retrieved competitors by supported shared market; a company can appear in multiple markets. Not a market-share estimate."}</p></div>}<div className={chart.length>1?"space-y-3":"space-y-3 xl:col-span-2"}>
    {records.map((r,i)=>{
      const evidence = [...new Map((r.evidence?.length?r.evidence:[r]).filter(e=>safe(e.source_url)).map(e=>[e.source_url.split("?")[0],e])).values()];
      return <div key={r.name+i} className="rounded-lg border border-slate-100 p-3">
        <div className="flex flex-wrap gap-2 items-center"><span className="font-semibold text-slate-800">{r.name}</span><span className="text-xs text-blue-700 bg-blue-50 px-2 py-1 rounded-full">{r.segments?.length?r.segments.join(", "):r.relationship_type||"Reported relationship"}</span></div>
        <p className="text-xs text-slate-500 mt-2">{r.confidence==="primary_source"?"Primary-source excerpt":r.confidence==="corroborated_excerpts"?"Multiple publisher excerpts":"Reported by one source"}{r.reported_date?" · "+r.reported_date:""}</p>
        {r.evidence_quote && <p className="text-sm text-slate-600 mt-1">{r.evidence_quote}</p>}
        {r.product && <p className="text-xs text-slate-500 mt-1">Business/product: {r.product} <Source url={r.ownership_evidence?.source_url}/></p>}
        <div className="flex gap-3 flex-wrap mt-2">{evidence.slice(0,4).map((e,j)=><Source key={e.source_url} url={e.source_url} label={"Source "+(j+1)}/>)}</div>
      </div>;
    })}
  </div></div><p className="text-xs text-slate-500 mt-3">Reported relationships in retrieved evidence; not an exhaustive ranking or independent full-document verification.</p></Card>;
}
function Comparison({companies}) {
  const rows = [["Industry","industry"],["CEO","ceo"],["Founded","founded"],["Headquarters","headquarters"],["Annual revenue","revenue"],["Employees","employees"],["Net income","net_income"]];
  return <Card title="Company comparison"><p className="text-xs text-slate-500 mb-3">{companies.length} researched companies · Reported figures retain original periods, currencies and entity scope. No currency conversion or overall ranking.</p><div className="overflow-x-auto research-comparison-table"><table className="w-full text-sm text-left border-collapse"><thead><tr><th className="p-3">Metric</th>{companies.map((c,i)=><th key={i} className="p-3 align-top"><div className="flex flex-col gap-2"><CompanyMark key={c.name} data={c}/><span>{c.name}</span>{c.financial_scope==="parent_company_consolidated"&&<span className="text-xs font-normal text-slate-500">Financials: {c.legal_name||"parent company"}</span>}</div></th>)}</tr></thead><tbody>{rows.map(([label,key])=><tr key={key} className="border-t border-slate-100"><th scope="row" className="p-3 font-medium text-slate-600">{label}</th>{companies.map((c,i)=><td key={i} className="p-3 align-top min-w-[140px]">{present(c[key])?compactMoney(c[key]):"Not reported"}{c.fact_evidence?.[key]?.period_end&&<div className="text-xs text-slate-500">{c.fact_evidence[key].period_end}</div>}<Source url={c.fact_evidence?.[key]?.source_url}/></td>)}</tr>)}{[["Net margin","net_margin"],["Revenue growth","revenue_growth"]].map(([label,key])=><tr key={key} className="border-t border-slate-100"><th scope="row" className="p-3 font-medium text-slate-600">{label}</th>{companies.map((c,i)=>{const value=c.calculated_metrics?.[key];return <td key={i} className="p-3 align-top">{Number.isFinite(value?.value)?`${fmt(value.value)}%`:"Not reported"}{value?.period&&<div className="text-xs text-slate-500">{value.period}</div>}<Source url={value?.source_url}/></td>})}</tr>)}</tbody></table></div></Card>;
}
export default function AdaptiveResearchPanel({data,companies=[],currentIndex=0,onNavigate,onSelectCompany,onRequestAnalysis,busy=false,comparisonRequest=0,onGenerateBestPlan,generatingPlan=false}) {
  const [compare,setCompare]=useState(false);
  const reportRef=React.useRef(null);
  const comparable=companies.filter(c=>!c.is_recommendation);
  const comparisonVisible=compare&&comparable.length>1;
  React.useEffect(()=>{setCompare(false);if(reportRef.current)reportRef.current.scrollTop=0;},[data?.name]);
  React.useEffect(()=>{if(comparisonRequest){setCompare(true);if(reportRef.current)reportRef.current.scrollTop=0;}},[comparisonRequest]);
  function showCompany(index){setCompare(false);onSelectCompany(index);if(reportRef.current)reportRef.current.scrollTop=0;}
  function navigate(direction){setCompare(false);onNavigate(direction);if(reportRef.current)reportRef.current.scrollTop=0;}
  function toggleComparison(){setCompare(!comparisonVisible);if(reportRef.current)reportRef.current.scrollTop=0;}
  if(!data) return <div className="card h-[calc(100vh-140px)] flex flex-col items-center justify-center text-slate-500 gap-3"><Building2 size={40}/><h3 className="font-semibold">Research a company</h3><p className="text-sm">Your available evidence will appear here.</p></div>;
  const fields=[["CEO","ceo"],["Headquarters","headquarters"],["Founded","founded"]];
  const metrics=[["Annual revenue","revenue"],["Employees","employees"],["Net income","net_income"]];
  const calc=Object.entries(data.calculated_metrics||{});
  const overview=data.company_overview?.complete_sentence!==false && !/(?:\.{3}|…)\s*$/.test(data.company_overview?.text||"") ? data.company_overview : null;
  const strategies=[["Go-to-market",data.gtm_strategy],["Sales recommendations",data.sales_strategy]].filter(([,text])=>present(text));
  const revenue=validRows(data.revenue_trend,"revenue"), income=validRows(data.net_income_trend,"net_income"), funding=validRows(data.funding_history,"amount");
  const sources=[...new Map((data.sources||[]).filter(s=>safe(s.url)).map(s=>[s.url.split("?")[0],s])).values()];
  const missing=[["Revenue","revenue"],["Employees","employees"],["CEO","ceo"],["Headquarters","headquarters"],["Founded","founded"]].filter(([,key])=>!present(data[key])).map(([label])=>label);
  return <div ref={reportRef} className="research-report card h-[calc(100vh-140px)] overflow-y-auto border-slate-200/60 shadow-sm bg-slate-50/30">
    <div className="research-actions p-4 bg-white border-b border-slate-100 flex flex-wrap items-center gap-2">
      {companies.length>1&&<><button aria-label="Previous company" className="research-tool research-arrow" disabled={currentIndex===0} onClick={()=>navigate("prev")}><ArrowLeft size={16}/></button><button aria-label="Next company" className="research-tool research-arrow" disabled={currentIndex===companies.length-1} onClick={()=>navigate("next")}><ArrowRight size={16}/></button>
      <select aria-label="Choose researched company" className="research-company-select research-tool" value={comparisonVisible?"comparison":currentIndex} onChange={e=>{if(e.target.value!=="comparison")showCompany(Number(e.target.value));}}>{comparisonVisible&&<option value="comparison" disabled>Comparison view</option>}{companies.map((c,i)=><option key={c.name+i} value={i}>{c.name}</option>)}</select>{comparable.length>1&&<button aria-pressed={comparisonVisible} onClick={toggleComparison} className="research-compare-button research-tool"><BarChart3 size={15}/>{comparisonVisible?"Back to company":"Compare companies"}</button>}</>}
      {comparable.length>1&&<button className="research-tool" disabled={busy} onClick={onGenerateBestPlan}>{generatingPlan?"Generating...":"Generate Best Plan"}</button>}<button className="research-tool research-save" onClick={()=>window.print()}><Download size={14}/> Save report / PDF</button>
    </div>
    {comparisonVisible?<main className="p-5 space-y-5"><p className="research-kicker text-xs font-semibold tracking-widest uppercase">ResearchIQ · Comparative intelligence report</p><Comparison companies={comparable}/></main>:<><header className="research-cover p-6 bg-white border-b border-slate-100"><p className="research-kicker text-xs font-semibold tracking-widest uppercase mb-3">ResearchIQ · Company intelligence report</p><div className="flex items-start gap-3"><CompanyMark key={data.name} data={data}/><div><h2 className="text-2xl font-bold text-slate-900">{data.name}</h2>{present(data.industry)&&<p className="text-sm text-slate-500">{data.industry}</p>}{present(data.tagline)&&<p className="text-sm text-slate-500">{data.tagline}</p>}{safe(data.company_website)&&<Source url={data.company_website} label="Company website"/>}{data.researched_at&&<p className="text-xs text-slate-500 mt-1">Report prepared {new Date(data.researched_at).toLocaleDateString()}</p>}</div></div>
    {data.financial_scope==="parent_company_consolidated"&&<p className="text-xs text-slate-500 mt-3">Financials refer to {data.legal_name||"parent company"} consolidated.</p>}
    <div className="research-facts grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-5">{[...metrics,...fields].map(([label,key])=><div key={key} className="research-fact rounded-lg bg-slate-50 border border-slate-100 p-3"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold text-slate-900">{present(data[key])?compactMoney(data[key]):data.field_status?.[key]==="temporarily_unavailable"?"Temporarily unavailable":"Not publicly established"}</p>{data.fact_evidence?.[key]?.period_end&&<p className="text-xs text-slate-500">As of {data.fact_evidence[key].period_end}</p>}{data.fact_evidence?.[key]?.kind&&<p className="text-xs text-slate-500">{data.fact_evidence[key].kind.startsWith("official")?"Official filing":data.fact_evidence[key].verification==="corroborated_excerpts"?"Corroborated excerpts":"Reported evidence"}</p>}<Source url={data.fact_evidence?.[key]?.source_url}/></div>)}{calc.map(([key,value])=><div key={key} className="research-fact rounded-lg bg-slate-50 border border-slate-100 p-3"><p className="text-xs text-slate-500">{key==="net_margin"?"Net margin":"Revenue growth"}</p><p className="font-semibold text-slate-900">{fmt(value.value)}%</p><p className="text-xs text-slate-500">Calculated · {value.period}</p><Source url={value.source_url}/></div>)}</div>
    </header>
    <main className="p-5 space-y-5">
      {(overview?.text||data.business_segments?.length>0)&&<Card title="Company profile">
        {overview?.text?<><p className="text-sm text-slate-600 leading-relaxed">{overview.text}</p><Source url={overview.source_url}/></>:<p className="text-xs text-slate-500">A complete company description was not established from the retrieved evidence.</p>}
        {/* Fundamental information is grouped in the report header. */}
        {data.business_segments?.length>0&&<><h4 className="font-medium text-sm mt-4 mb-2">Business areas</h4><div className="flex flex-wrap gap-2">{data.business_segments.map(r=><span key={r.name} className="bg-blue-50 text-blue-700 rounded-full px-3 py-1 text-xs" title={r.evidence_quote}>{r.name} <Source url={r.source_url} label=""/></span>)}</div></>}
      </Card>}
      {(data.evidence_insights?.length>0||strategies.length>0)&&<Card title="Strategic insights">
        {!!data.evidence_insights?.length&&<div className="space-y-2">{data.evidence_insights.map((r,i)=><div key={i} className="text-sm rounded-lg bg-slate-50 p-3"><span className="font-semibold">{r.label}: </span>{r.text} <Source url={r.source_url}/></div>)}</div>}
        {strategies.length>0?<div className="mt-4 space-y-4">{strategies.map(([label,text])=><div key={label}><h4 className="font-semibold text-sm mb-1">{label}</h4><div className="report-markdown text-sm text-slate-600 leading-relaxed"><ReactMarkdown components={{a:({children})=><span>{children}</span>}}>{text}</ReactMarkdown></div></div>)}<p className="text-xs italic text-slate-500">AI-generated recommendations, not independently verified.</p></div>:<p className="mt-3 text-xs text-slate-500">Evidence-based observations are available independently of AI recommendations.</p>}
        <button className="research-actions mt-3 px-3 py-2 rounded-lg bg-blue-50 text-blue-700 text-xs font-medium disabled:opacity-40" disabled={busy} onClick={()=>onRequestAnalysis?.("Research "+data.name+" sales strategy")}>Generate AI recommendations</button>
      </Card>}
      {(revenue.length>0||income.length>0||funding.length>0)&&<><h3 className="research-financial-heading font-semibold text-slate-800">Financial performance</h3><div className="research-financial-grid grid grid-cols-1 md:grid-cols-2 gap-4"><Trend rows={revenue} field="revenue" title="Revenue history" color="#10b981"/><Trend rows={income} field="net_income" title="Net income history" color="#3b82f6"/>{!revenue.length&&funding.length>0&&<Trend rows={funding} field="amount" title="Reported funding" color="#8b5cf6"/>}</div></>}
      {!!data.segment_revenue?.length&&<Card title="Reported segment revenue"><p className="text-xs text-slate-500 mb-3">USD millions · {data.segment_revenue[0].period_end} · may exclude reconciliation items.</p><HorizontalChart rows={data.segment_revenue} field="revenue" color="#10b981"/><Source url={data.segment_revenue[0].source_url}/></Card>}
      <RelationshipCards records={data.competitor_details} kind="Competitive landscape"/>
      <RelationshipCards records={data.partner_details} kind="Business collaborations"/>
      {!!data.recent_developments?.length&&<Card title="Recent reported developments"><div className="space-y-3">{data.recent_developments.map((r,i)=><div key={r.source_id||i} className="border-b border-slate-100 pb-3"><h4 className="text-sm font-semibold">{r.title}</h4>{r.reported_date&&<p className="text-xs text-slate-500">{r.reported_date}</p>}<p className="text-sm text-slate-600 mt-1">{r.evidence_quote}</p><Source url={r.source_url}/></div>)}</div></Card>}
      {!!sources.length&&<Card title="Research sources" className="report-references"><details><summary className="cursor-pointer text-sm text-blue-600">View {sources.length} evidence links</summary><div className="grid gap-2 mt-3">{sources.map((s,i)=><div key={s.url} className="border-b border-slate-100 pb-2 text-sm"><Source url={s.url} label={`${i+1}. ${s.title||s.url}`}/><p className="text-xs text-slate-500">{s.topic?.replaceAll("_"," ")||"Public research evidence"}</p></div>)}</div></details></Card>}
      <Card title="Research coverage"><p className="text-sm text-slate-600">{5-missing.length} of 5 basic factual fields established. This counts only revenue, employees, CEO, headquarters and founding year, not overall completeness.</p><p className="text-xs text-slate-500 mt-2">Supported coverage: {data.competitor_details?.length||0} competitor(s) · {data.partner_details?.length||0} partner(s) · {revenue.length} annual revenue period(s). Coverage depends on available sources.</p>{missing.length>0&&<p className="text-xs text-slate-500 mt-2">Fields not established in this search: {missing.join(", ")}.</p>}{data.retained_fields&&Object.keys(data.retained_fields).length>0&&<p className="text-xs text-slate-500 mt-2">Some evidence was retained from an earlier search; original reported dates remain attached.</p>}</Card>
    </main></>}
  </div>;
}
