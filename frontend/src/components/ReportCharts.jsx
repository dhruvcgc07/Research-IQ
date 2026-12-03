import React from "react";

const palette = ["#0ea5e9", "#10b981", "#a78bfa", "#f59e0b", "#fb7185", "#64748b"];
const format = n => Number(n).toLocaleString("en-US", {maximumFractionDigits: 2});
const compact = n => new Intl.NumberFormat("en-US", {notation:"compact",maximumFractionDigits:1}).format(n);

// Vector charts resize with their viewBox, including during browser printing.
export function AnnualChart({rows, field, line=false, color="#0ea5e9"}) {
  const width=640, height=242, left=80, right=18, top=16, bottom=36;
  const values=rows.map(r=>r[field]).filter(Number.isFinite);
  if (!values.length) return null;
  const min=Math.min(0,...values), max=Math.max(0,...values), span=max-min||1;
  const x=i=>left+(i+.5)*(width-left-right)/rows.length;
  const y=v=>top+(max-v)*(height-top-bottom)/span;
  const barWidth=Math.min(48,(width-left-right)/rows.length*.65);
  const ticks=Array.from({length:5},(_,i)=>min+span*i/4);
  return <svg className="report-vector-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${field.replaceAll('_',' ')} by fiscal year`}>
    {ticks.map((v,i)=><g key={i}><line x1={left} x2={width-right} y1={y(v)} y2={y(v)} className="chart-gridline"/><text x={left-8} y={y(v)+4} textAnchor="end" className="chart-label">{compact(v)}</text></g>)}
    {min<0&&max>0&&<line x1={left} x2={width-right} y1={y(0)} y2={y(0)} stroke="#64748b" strokeWidth="1.3"/>}
    {rows.map((r,i)=><g key={`${r.year}-${i}`}><text x={x(i)} y={height-12} textAnchor="middle" className="chart-label">{r.year}</text>{Number.isFinite(r[field])&&<>{line?<>{i>0&&Number.isFinite(rows[i-1][field])&&<line x1={x(i-1)} x2={x(i)} y1={y(rows[i-1][field])} y2={y(r[field])} stroke={color} strokeWidth="3"/>}<circle cx={x(i)} cy={y(r[field])} r="5" fill={color}><title>{r.year}: {format(r[field])}</title></circle></>:<rect x={x(i)-barWidth/2} y={Math.min(y(0),y(r[field]))} width={barWidth} height={Math.abs(y(r[field])-y(0))} rx="3" fill={color}><title>{r.year}: {format(r[field])}</title></rect>}</>}</g>)}
  </svg>;
}

export function HorizontalChart({rows, field, color="#0ea5e9"}) {
  const values=rows.filter(r=>Number.isFinite(r[field]));
  if(!values.length)return null;
  const max=Math.max(0,...values.map(r=>Math.abs(r[field])))||1;
  return <div className="report-horizontal-chart" role="img" aria-label="Reported values by category">{values.map((r,i)=><div key={i} className="report-horizontal-row"><div className="flex items-baseline justify-between gap-3 text-xs"><span>{r.name}</span><strong>{format(r[field])}</strong></div><div className="report-bar-track"><div className="report-bar-fill" style={{width:`${Math.abs(r[field])/max*100}%`,backgroundColor:r[field]<0?"#fb7185":color}}/></div></div>)}</div>;
}

export function PartnerChart({rows, records}) {
  if (rows.length<2) return <div className="partner-network"><div className="partner-network-hub">{records.length} reported {records.length===1?"partner":"partners"}</div><div className="partner-network-names">{records.map((r,i)=><span key={i}>{r.name}</span>)}</div></div>;
  const total=rows.reduce((s,r)=>s+r.count,0), radius=62, circumference=2*Math.PI*radius;
  let offset=0;
  return <svg className="report-vector-chart report-donut" viewBox="0 0 220 174" role="img" aria-label="Reported partnership categories"><circle cx="110" cy="87" r={radius} fill="none" stroke="#334155" strokeWidth="25"/>{rows.map((r,i)=>{const length=r.count/total*circumference;const start=offset;offset+=length;return <circle key={r.name} cx="110" cy="87" r={radius} fill="none" stroke={palette[i%palette.length]} strokeWidth="25" strokeDasharray={`${length} ${circumference-length}`} strokeDashoffset={-start} transform="rotate(-90 110 87)"><title>{r.name}: {r.count}</title></circle>;})}<text x="110" y="85" textAnchor="middle" className="chart-total">{total}</text><text x="110" y="103" textAnchor="middle" className="chart-label">relationships</text></svg>;
}
