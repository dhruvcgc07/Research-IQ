import React, {useState} from "react";
import ReactMarkdown from "react-markdown";
import RelationshipMap from "./RelationshipMap.jsx";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import {
  Building2,
  Users,
  DollarSign,
  TrendingUp,
  Target,
  Briefcase,
} from "lucide-react";

const strategyText = (value) => value && value !== "N/A"
  ? value.replace(/^AI analysis \/ recommendation \(not independently verified\):\s*/i, "")
  : "AI analysis unavailable.";
const publicValue = (value, status) => value && value !== "N/A" ? value : status === "temporarily_unavailable" ? "Temporarily unavailable" : "No reliable public data found";
const visible = value => value != null && value !== "N/A" && value !== "";
const safeSource = url => typeof url === "string" && /^https?:\/\//i.test(url) ? url : undefined;
function SourceLink({url, children = "Source ↗"}) {
  const href = safeSource(url);
  return href ? <a href={href} target="_blank" rel="noreferrer" className="text-xs font-medium text-blue-600 hover:underline">{children}</a> : null;
}
function CompanyLogo({name, src, website}) {
  const [failed, setFailed] = useState(false);
  const fallback = safeSource(website) ? "https://www.google.com/s2/favicons?sz=128&domain_url=" + encodeURIComponent(website) : null;
  const [fallbackFailed, setFallbackFailed] = useState(false);
  const image = !failed && safeSource(src) ? src : !fallbackFailed ? fallback : null;
  return <div className="w-14 h-14 rounded-xl bg-white border border-slate-200 flex items-center justify-center shrink-0 overflow-hidden">
    {image ? <img src={image} alt={name + " logo"} className="w-11 h-11 object-contain" onError={() => failed || image === fallback ? setFallbackFailed(true) : setFailed(true)} /> : <Building2 size={25} className="text-slate-400" />}
  </div>;
}
function annualChart(rows, metric, official) {
  if (!rows.length) return [];
  const byYear = new Map(rows.map(r => [Number(r.year), r]));
  const last = Math.max(...byYear.keys());
  const first = official ? last - 4 : Math.max(last - 4, Math.min(...byYear.keys()));
  return Array.from({length: last - first + 1}, (_, i) => {
    const year = first + i;
    return byYear.get(year) || {year: String(year), [metric]: null, missing: true};
  });
}

export default function AccountPlanPanel({
  data,
  companies = [],
  currentIndex = 0,
  onNavigate,
  onSelectCompany,
}) {
  if (!data)
    return (
      <div className="card h-[calc(100vh-140px)] flex flex-col items-center justify-center text-slate-400 p-8 text-center border-dashed">
        <div className="w-16 h-16 bg-slate-50 rounded-full flex items-center justify-center mb-4">
          <Building2 className="text-slate-300" size={32} />
        </div>
        <h3 className="text-lg font-medium text-slate-600">No Company Data</h3>
        <p className="text-sm mt-2 max-w-xs">
          Company insights and account plans will appear here after you ask a
          question.
        </p>
      </div>
    );

  const partners = data.partner_details || [];
  const funding = data.funding_history || [];
  const revenueTrend = annualChart(data.revenue_trend || [], "revenue", data.financial_source === "sec_edgar");
  const competitors = data.competitor_details || [];
  const netIncome = annualChart(data.net_income_trend || [], "net_income", data.financial_source === "sec_edgar");
  const fundingChart = funding.length ? funding : netIncome;

  return (
    <div className="card h-[calc(100vh-140px)] overflow-y-auto border-slate-200/60 shadow-sm bg-slate-50/30">
      {/* ---------- NAVIGATION HEADER ---------- */}
      {companies.length > 1 && (
        <div className="p-4 bg-gradient-to-r from-blue-50 to-purple-50 border-b border-slate-200 sticky top-0 z-20">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-slate-700">
                Company {currentIndex + 1} of {companies.length}
              </span>
              <span className="px-2 py-0.5 bg-blue-100 text-blue-700 text-xs font-medium rounded">
                {data.name || "Unknown"}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => onNavigate("prev")}
                disabled={currentIndex === 0}
                className="px-3 py-1.5 bg-white rounded-lg text-sm font-medium text-slate-600 shadow-sm border border-slate-200 hover:bg-slate-50 transition disabled:opacity-40 disabled:cursor-not-allowed"
              >
                ← Previous
              </button>
              <button
                onClick={() => onNavigate("next")}
                disabled={currentIndex === companies.length - 1}
                className="px-3 py-1.5 bg-white rounded-lg text-sm font-medium text-slate-600 shadow-sm border border-slate-200 hover:bg-slate-50 transition disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Next →
              </button>
            </div>
          </div>

          {/* Company Tabs */}
          <div className="flex gap-2 overflow-x-auto pb-2 scrollbar-hide">
            {companies.map((company, idx) => (
              <button
                key={idx}
                onClick={() => onSelectCompany(idx)}
                className={`
                  whitespace-nowrap px-3 py-1.5 rounded-lg text-xs font-medium transition
                  ${
                    idx === currentIndex
                      ? "bg-blue-600 text-white shadow-md"
                      : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
                  }
                `}
              >
                {company.name || `Company ${idx + 1}`}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* ---------- HEADER SECTION ---------- */}
      <div className="p-6 bg-white border-b border-slate-100 sticky top-0 z-10">
        <div className="flex items-start gap-3">
          <CompanyLogo key={data.name} name={data.name || "Company"} src={data.company_logo} website={data.company_website}/>
          <div>
            <h2 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
              {data.name || "Company Name"}
            </h2>
            <div className="flex items-center gap-2 text-sm text-slate-500 mt-1">
              <span className="px-2 py-0.5 bg-slate-100 rounded text-slate-600 font-medium">
                {data.industry || "Industry N/A"}
              </span>
              {visible(data.tagline) && <><span>•</span><span>{data.tagline}</span></>}
            </div>
          </div>
        </div>

        {/* Key Metrics */}
        <div className="grid grid-cols-2 gap-4 mt-6">
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-green-100 text-green-600 flex items-center justify-center">
              <DollarSign size={20} />
            </div>
            <div>
              <p className="text-xs text-slate-500 font-medium uppercase">
                Revenue
              </p>
              <p className="font-semibold text-slate-900">
                  {publicValue(data.revenue, data.field_status?.revenue)}
              </p>
              <SourceLink url={data.fact_evidence?.revenue?.source_url} />
            </div>
          </div>
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center">
              <Users size={20} />
            </div>
            <div>
              <p className="text-xs text-slate-500 font-medium uppercase">
                Employees
              </p>
              <p className="font-semibold text-slate-900">
                {publicValue(data.employees, data.field_status?.employees)}
              </p>
              {data.fact_evidence?.employees?.period_end && <p className="text-xs text-slate-500">As of {data.fact_evidence.employees.period_end}</p>}
              {data.retained_fields?.employees && <p className="text-xs text-slate-500">Previously retrieved</p>}
              <SourceLink url={data.fact_evidence?.employees?.source_url} />
            </div>
          </div>
        </div>
      </div>

      <div className="p-6 space-y-8">
        <section className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
          <h3 className="font-semibold text-slate-800 mb-3">Company Profile</h3>
          <p className="text-sm text-slate-600 leading-relaxed">{data.company_overview?.text || "No reliable public company description found."}</p>
          <SourceLink url={data.company_overview?.source_url} />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4">
            {[["CEO", "ceo"], ["Headquarters", "headquarters"], ["Founded", "founded"]].map(([label,key]) => <div key={key} className="bg-slate-50 p-3 rounded-lg">
              <p className="text-xs text-slate-500">{label}</p>
              <p className="text-sm font-semibold text-slate-800">{publicValue(data[key], data.field_status?.[key])}</p>
              <SourceLink url={data.fact_evidence?.[key]?.source_url} />
            </div>)}
          </div>
          {data.financial_scope === "parent_company_consolidated" && <p className="text-xs text-slate-500 mt-3">Financial metrics refer to {data.legal_name || "the parent company"} consolidated, rather than the subsidiary alone.</p>}
          <h4 className="text-sm font-semibold text-slate-700 mt-5 mb-2">Business areas supported by retrieved sources</h4>
          <div className="flex flex-wrap gap-2">{(data.business_segments || []).map(seg => <a key={seg.name} href={safeSource(seg.source_url)} target="_blank" rel="noreferrer" title={seg.evidence_quote} className="rounded-full bg-blue-50 px-3 py-1 text-xs text-blue-700">{seg.name} ↗</a>)}</div>
          {!data.business_segments?.length && <p className="text-xs text-slate-500">No business areas could be reliably identified.</p>}
        </section>
        {/* ---------- GTM / SALES STRATEGY ---------- */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
            <h3 className="font-semibold text-slate-800 flex items-center gap-2 mb-3">
              <Target size={18} className="text-blue-500" />
              Go-To-Market Strategy
            </h3>
            <div className="text-sm text-slate-600 leading-relaxed">
              <ReactMarkdown>{strategyText(data.gtm_strategy)}</ReactMarkdown>
            </div>
            {data.retained_fields?.gtm_strategy && <p className="text-xs text-slate-500 mt-2">Previously generated analysis</p>}
          </div>

          <div className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
            <h3 className="font-semibold text-slate-800 flex items-center gap-2 mb-3">
              <Briefcase size={18} className="text-purple-500" />
              Sales Motion
            </h3>
            <div className="text-sm text-slate-600 leading-relaxed">
              <ReactMarkdown>{strategyText(data.sales_strategy)}</ReactMarkdown>
            </div>
            {data.retained_fields?.sales_strategy && <p className="text-xs text-slate-500 mt-2">Previously generated analysis</p>}
          </div>
        </div>
        <p className="text-xs text-slate-500 italic">* AI-generated recommendations; not independently verified.</p>

        {/* ---------- CHARTS ROW 1 ---------- */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* FUNDING HISTORY */}
          <div className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
            <h3 className="font-semibold text-slate-800 mb-4 text-sm uppercase tracking-wide">
              {!funding.length && netIncome.length ? "Net Income History" : "Funding History"}
            </h3>
            {!funding.length && netIncome.length > 0 && <p className="text-xs text-slate-500 mb-2">No funding rounds reported. Showing net income history instead.</p>}
            {fundingChart.length > 0 ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={fundingChart}>
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke="#f1f5f9"
                    />
                    <XAxis
                      dataKey="year"
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 12, fill: "#64748b" }}
                    />
                    <YAxis
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 12, fill: "#64748b" }}
                    />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "8px",
                        border: "none",
                        boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)",
                      }}
                      cursor={{ fill: "#f8fafc" }}
                    />
                    <Bar
                      dataKey={funding.length ? "amount" : "net_income"}
                      name={funding.length ? "Reported funding (millions)" : "Net income (millions)"}
                      fill="#3b82f6"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-64 flex items-center justify-center text-slate-400 text-sm">
                No funding data available
              </div>
            )}
            {netIncome.some(r => r.missing) && !funding.length && <p className="text-xs text-slate-500 mt-2">Missing fiscal-year values are left blank.</p>}
          </div>

          {/* REVENUE TREND */}
          <div className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
            <h3 className="font-semibold text-slate-800 mb-4 text-sm uppercase tracking-wide">
              Revenue Trend {data.financial_scope === "parent_company_consolidated" && "(Parent consolidated)"}
            </h3>
            {revenueTrend.length > 0 ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={revenueTrend}>
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke="#f1f5f9"
                    />
                    <XAxis
                      dataKey="year"
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 12, fill: "#64748b" }}
                    />
                    <YAxis
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 12, fill: "#64748b" }}
                    />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "8px",
                        border: "none",
                        boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="revenue"
                      stroke="#10b981"
                      strokeWidth={3}
                      dot={{ fill: "#10b981", strokeWidth: 2 }}
                      activeDot={{ r: 6 }}
                      connectNulls={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-64 flex items-center justify-center text-slate-400 text-sm">
                No revenue trend data available
              </div>
            )}
            {revenueTrend.some(r => r.missing) && <p className="text-xs text-slate-500 mt-2">Missing reported fiscal years: {revenueTrend.filter(r => r.missing).map(r => r.year).join(", ")}. Gaps are not estimated.</p>}
          </div>
        </div>

        <section className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
          <h3 className="font-semibold text-slate-800 mb-3">Reported Segment Revenue</h3>
          {data.segment_revenue?.length ? <>
            <p className="text-xs text-slate-500 mb-3">USD millions · fiscal year ended {data.segment_revenue[0].period_end}. Reported segments may exclude reconciliation items and may not sum to total revenue.</p>
            <div className="space-y-2">{data.segment_revenue.map(r => <div key={r.name} className="flex justify-between gap-3 border-b border-slate-100 pb-2 text-sm"><span>{r.name}</span><span className="font-semibold">{r.revenue.toLocaleString("en-US", {maximumFractionDigits: 2})}</span></div>)}</div>
            <SourceLink url={data.segment_revenue[0].source_url} />
          </> : <p className="text-sm text-slate-500">Reported segment revenue was not available in supported official filings.</p>}
        </section>

        {/* ---------- CHARTS ROW 2 ---------- */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* PARTNER ECOSYSTEM */}
          <div className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
            <h3 className="font-semibold text-slate-800 mb-4 text-sm uppercase tracking-wide">
              Partner Ecosystem
            </h3>
            <RelationshipMap company={data.name} records={partners} coverage={data.relationship_coverage?.partners} kind="partners" accent="#2dd4bf" />
          </div>

          {/* COMPETITOR MATRIX */}
          <div className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
            <h3 className="font-semibold text-slate-800 mb-4 text-sm uppercase tracking-wide">
              Competitor Landscape
            </h3>
            <RelationshipMap company={data.name} records={competitors} coverage={data.relationship_coverage?.competitors} kind="competitors" accent="#60a5fa" />
          </div>
        </div>
        <section className="bg-white p-5 rounded-xl border border-slate-100 shadow-sm">
          <h3 className="font-semibold text-slate-800 mb-3">Recent Reported Developments</h3>
          {data.recent_developments?.length ? <div className="space-y-3">{data.recent_developments.map(event => <div key={event.source_id} className="border-b border-slate-100 pb-3">
            <p className="text-sm font-medium text-slate-700">{event.title}</p>
            {event.reported_date && <p className="text-xs text-slate-500">{event.reported_date}</p>}
            <p className="text-xs text-slate-500 mt-1">{event.evidence_quote}</p>
            <SourceLink url={event.source_url} />
          </div>)}</div> : <p className="text-sm text-slate-500">No relevant recent developments found in retrieved sources.</p>}
        </section>
      </div>
    </div>
  );
}
