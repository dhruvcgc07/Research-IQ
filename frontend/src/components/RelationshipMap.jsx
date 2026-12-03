import React from "react";
import { Network } from "lucide-react";

// Node size and layout represent relationships only, not a ranking or market share.
export default function RelationshipMap({ company, records = [], coverage, accent = "#22d3ee", kind }) {
  const unique = Array.from(new Map(records.filter(r => r?.name && r.name.toLowerCase() !== company?.toLowerCase()).map(r => [r.name.toLowerCase(), r])).values()).slice(0, 10);
  const label = (text, max = 17) => text.length > max ? text.slice(0, max - 1) + "…" : text;
  const safeLink = (url) => typeof url === "string" && /^https?:\/\//i.test(url) ? url : undefined;
  if (!unique.length) return (
    <div className="h-64 flex flex-col items-center justify-center text-center gap-3 text-sm text-slate-400">
      <Network size={38} style={{ color: accent }} />
      <p>No sufficiently supported {kind} found in the retrieved evidence.</p>
      {coverage && <p className="text-xs">{coverage.candidates_checked} candidates checked; unsupported names omitted.</p>}
      {coverage?.rejection_reasons && <p className="text-xs text-slate-500">Identity unresolved: {coverage.rejection_reasons.identity_unresolved}; insufficient shared-market evidence: {coverage.rejection_reasons.no_scoped_evidence}.</p>}
    </div>
  );
  const nodes = unique.slice(0, 6).map((row, i) => {
    const side = i % 2;
    const position = Math.floor(i / 2);
    return { ...row, x: side ? 335 : 65, y: [44, 132, 220][position] };
  });
  return (
    <div>
      <div className="rounded-xl bg-slate-50 border border-slate-100">
        <svg viewBox="0 0 400 264" role="img" aria-label={`${company} ${kind} relationship map`} className="w-full h-64">
          {nodes.map(n => <path key={n.name} d={`M200 132 L${n.x} ${n.y}`} stroke={accent} strokeWidth="1.5" strokeOpacity=".48" strokeDasharray="4 4" />)}
          <circle cx="200" cy="132" r="43" fill="#15384b" stroke={accent} strokeWidth="1.6" />
          <circle cx="200" cy="116" r="10" fill={accent} fillOpacity=".2" />
          <text x="200" y="119" textAnchor="middle" fontSize="12" fill={accent}>◆</text>
          <text x="200" y="140" textAnchor="middle" fill="#f1f5f9" fontSize="11" fontWeight="700">{label(company || "Company", 14)}</text>
          {nodes.map(n => <g key={n.name}>
            <title>{n.name}: {n.evidence_quote || "Reported relationship"}</title>
            <rect x={n.x - 58} y={n.y - 23} width="116" height="46" rx="12" fill="#151e2e" stroke={accent} strokeOpacity=".65" />
            <circle cx={n.x} cy={n.y - 7} r="7" fill={accent} fillOpacity=".2" />
            <text x={n.x} y={n.y - 4} textAnchor="middle" fontSize="9" fill={accent}>{n.name[0].toUpperCase()}</text>
            <text x={n.x} y={n.y + 13} textAnchor="middle" fill="#f1f5f9" fontSize="10" fontWeight="600">{label(n.name)}</text>
          </g>)}
        </svg>
      </div>
      <div className="space-y-2 mt-4">
        {unique.map(n => <details key={n.name} className="text-xs border-b border-slate-100 pb-2">
          <summary className="cursor-pointer font-medium text-slate-700">{n.name} <span className="font-normal text-slate-500">· {n.segments?.length ? n.segments.join(", ") : n.relationship_type}</span></summary>
          {n.reported_date && <p className="text-slate-500 mt-1">Reported: {n.reported_date}</p>}
          <p className="text-slate-500 mt-1">{n.confidence === "primary_source" ? "Primary-source excerpt" : n.confidence === "reported_single_source" ? "Reported by one source — not independently corroborated" : "Corroborated excerpts from separate domains"}</p>
          <p className="text-slate-500 mt-1">{n.evidence_quote}</p>
          {n.product && <p className="text-slate-500 mt-1">Competing product: {n.product}{safeLink(n.ownership_evidence?.source_url) && <> · <a href={safeLink(n.ownership_evidence.source_url)} target="_blank" rel="noreferrer" className="text-blue-600">Ownership source ↗</a></>}</p>}
          <div className="flex flex-wrap gap-2 mt-1">{(n.evidence?.length ? n.evidence : [n]).filter(e => safeLink(e.source_url)).map((e,i) => <a key={e.source_id || i} href={safeLink(e.source_url)} target="_blank" rel="noreferrer" className="text-blue-600" title={e.evidence_quote}>Source {i+1} ↗</a>)}</div>
        </details>)}
      </div>
      <p className="text-xs text-slate-500 mt-3">{unique.length} supported relationships{coverage ? ` out of ${coverage.candidates_checked} checked candidates` : ""} · search excerpts, not independently verified full documents. Positions do not represent market share.</p>
    </div>
  );
}
