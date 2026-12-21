"use client";

import { useEffect, useState } from "react";

type Metrics = {correct: number; total: number; false_accepts: number; support_precision: number | null; support_recall: number | null; conflict_recall: number | null; needs_review: number};
type Case = {id: string; claim: string; expected: string; baseline: string; current: string; reason: string};
type Benchmark = {dataset: string; scope: string; baseline_version: string; current_version: string; baseline: Metrics; current: Metrics; cases: Case[]};
const api = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "").replace(/\/api$/, "") + "/api/evaluation/verification-benchmark";

const percentage = (value: number | null) => value === null ? "—" : `${Math.round(value * 100)}%`;

export default function VerificationBenchmark() {
  const [data, setData] = useState<Benchmark | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [onlyMisses, setOnlyMisses] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function run() {
      setLoading(true);
      setError("");
      try {
        const response = await fetch(api, { signal: controller.signal, cache:"no-store" });
        if (!response.ok) throw new Error("Benchmark API unavailable");
        const result: Benchmark = await response.json();
        if (!controller.signal.aborted) setData(result);
      } catch {
        if (!controller.signal.aborted) setError("Could not run the verification benchmark. Check the backend connection.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void run();
    return () => controller.abort();
  }, [refresh]);

  const metrics: {label:string; format:(m:Metrics)=>string; lower?:boolean}[] = [
    {label:"Correct verdicts",format:m=>`${m.correct}/${m.total}`},
    {label:"False accepts",format:m=>String(m.false_accepts),lower:true},
    {label:"Support precision",format:m=>percentage(m.support_precision)},
    {label:"Support recall",format:m=>percentage(m.support_recall)},
    {label:"Conflict recall",format:m=>percentage(m.conflict_recall)},
    {label:"Abstentions (needs review)",format:m=>String(m.needs_review)},
  ];
  return <section className="space-y-4 rounded-lg border border-border bg-bg-surface p-4">
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div><h2 className="text-sm font-semibold text-text-primary">Verification benchmark</h2><p className="mt-1 text-xs text-text-muted">Labeled synthetic passages · baseline vs current verifier</p></div>
      <button disabled={loading} onClick={()=>setRefresh(x=>x+1)} className="rounded-md border border-border px-3 py-2 text-xs text-accent disabled:opacity-40">{loading?"Running…":"Run benchmark"}</button>
    </div>
    {error && <p role="alert" className="text-sm text-rose-300">{error}</p>}
    {!loading && !error && data && <>
      <p className="rounded-md border border-border bg-bg-base p-3 text-xs leading-5 text-text-muted">{data.scope} An abstention is a missed verdict when the human label is support or conflict; no source is fetched. Dataset: {data.dataset}.</p>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm">
        <thead className="text-xs text-text-muted"><tr><th className="pb-2">Metric</th><th className="pb-2">{data.baseline_version}</th><th className="pb-2">{data.current_version}</th></tr></thead>
        <tbody>{metrics.map(m=><tr key={m.label} className="border-t border-border"><th className="py-2 text-xs font-normal text-text-secondary">{m.label}</th><td className="py-2 font-mono text-xs text-text-muted">{m.format(data.baseline)}</td><td className="py-2 font-mono text-xs text-text-primary">{m.format(data.current)}</td></tr>)}</tbody>
      </table></div>
      <div className="flex flex-wrap justify-between gap-2"><h3 className="text-sm font-semibold text-text-primary">Case results</h3><label className="flex items-center gap-2 text-xs text-text-muted"><input type="checkbox" checked={onlyMisses} onChange={e=>setOnlyMisses(e.target.checked)} /> Show current misses only</label></div>
      <div className="max-h-96 overflow-auto space-y-2">{data.cases.filter(c=>!onlyMisses||c.current!==c.expected).map(c=><article className="rounded-md border border-border p-3" key={c.id}>
        <div className="flex flex-wrap gap-2 items-center justify-between"><p className="text-xs font-medium text-text-primary">{c.claim}</p><span className={c.current===c.expected?"text-xs text-emerald-400":"text-xs text-amber-300"}>{c.current===c.expected?"Match":"Miss"}</span></div>
        <p className="mt-2 text-xs text-text-muted">Expected: {c.expected} · Before: {c.baseline} · Now: {c.current}</p><p className="mt-1 text-xs text-text-muted">{c.reason}</p>
      </article>)}</div>
    </>}
  </section>;
}
