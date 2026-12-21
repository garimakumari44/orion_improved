"use client";

import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Activity, AlertTriangle, FileSearch, ShieldCheck } from "lucide-react";
import { getResearch } from "@/lib/api/researchApi";
import type { ApiResearchResult } from "@/types";
import VerificationBenchmark from "../evaluation/VerificationBenchmark";

interface ReliabilityPageProps {
  researchId: string | null;
}

type AnyRecord = Record<string, unknown>;
type ClaimStatus = "verified" | "needs_review" | "unsupported" | "conflicting";

interface ClaimRow {
  claim: string;
  status: ClaimStatus;
  reason: string;
  evidence: AnyRecord[];
}

function isRecord(value: unknown): value is AnyRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function text(value: unknown, fallback = "") {
  return typeof value === "string" && value.trim() ? value.trim() : fallback;
}

function findCritic(value: unknown, depth = 0): AnyRecord | null {
  if (depth > 7) return null;
  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findCritic(item, depth + 1);
      if (found) return found;
    }
    return null;
  }
  if (!isRecord(value)) return null;

  const agent = text(value.agent_name || value.agent || value.name).toLowerCase();
  const payload = isRecord(value.data) ? value.data : value;
  if (agent.includes("critic") && (isRecord(payload.verification) || isRecord(payload.quality))) {
    return payload;
  }
  if (isRecord(value.critic_analysis)) return value.critic_analysis;

  for (const key of ["agent_results", "data", "result", "results", "output"]) {
    const found = findCritic(value[key], depth + 1);
    if (found) return found;
  }
  for (const [key, entry] of Object.entries(value)) {
    if (key.toLowerCase().includes("critic")) {
      const found = findCritic(entry, depth + 1);
      if (found) return found;
      if (isRecord(entry) && isRecord(entry.verification)) return entry;
    }
  }
  return null;
}

function normalizeClaims(verification: AnyRecord | null): ClaimRow[] {
  if (!verification) return [];
  const raw = asArray(verification.results);
  if (raw.length) {
    return raw.filter(isRecord).map((item) => ({
      claim: text(item.claim, "Claim text unavailable"),
      status: ((item.status === "verified" && verification.verification_version !== "passage-v2" ? "needs_review" : text(item.status, "needs_review")) as ClaimStatus),
      reason: item.status === "verified" && verification.verification_version !== "passage-v2" ? "Legacy verdict; rerun research to apply the current verifier." : text(item.reason, "No verification explanation was recorded."),
      evidence: asArray(item.evidence).filter(isRecord),
    }));
  }

  const legacy = [
    ...asArray(verification.verified).filter(isRecord),
    ...asArray(verification.failed).filter(isRecord),
  ];
  return legacy.map((item) => ({
    claim: text(item.claim, "Claim text unavailable"),
    status: "needs_review" as ClaimStatus,
    reason: text(item.reason, "Legacy verification result; details may be limited."),
    evidence: asArray(item.evidence).filter(isRecord),
  }));
}

function StatusPill({ status }: { status: ClaimStatus }) {
  const styles: Record<ClaimStatus, string> = {
    verified: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    needs_review: "border-amber-500/30 bg-amber-500/10 text-amber-300",
    unsupported: "border-rose-500/30 bg-rose-500/10 text-rose-300",
    conflicting: "border-orange-500/30 bg-orange-500/10 text-orange-300",
  };
  const labels: Record<ClaimStatus, string> = {
    verified: "Passage supported",
    needs_review: "Needs review",
    unsupported: "Unsupported",
    conflicting: "Conflicting",
  };
  return <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] ${styles[status] || styles.needs_review}`}>{labels[status] || "Needs review"}</span>;
}

export function ReliabilityPage({ researchId }: ReliabilityPageProps) {
  const [result, setResult] = useState<ApiResearchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    if (!researchId) {
      setResult(null);
      setError(null);
      return () => { active = false; };
    }
    setResult(null);
    setLoading(true);
    setError(null);
    getResearch(researchId)
      .then((data) => { if (active) setResult(data); })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Unable to load reliability data.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [researchId]);

  const critic = useMemo(() => findCritic(result?.agent_results), [result]);
  const verification = critic && isRecord(critic.verification) ? (critic.verification as AnyRecord) : null;
  const claims = useMemo(() => normalizeClaims(verification), [verification]);
  const counts = useMemo(() => ({
    verified: claims.filter((item) => item.status === "verified").length,
    needs_review: claims.filter((item) => item.status === "needs_review").length,
    unsupported: claims.filter((item) => item.status === "unsupported").length,
    conflicting: claims.filter((item) => item.status === "conflicting").length,
  }), [claims]);
  const evidenceCount = asArray(result?.evidence).length;
  const verifiedRate = claims.length ? Math.round((counts.verified / claims.length) * 100) : null;

  if (!researchId) {
    return <div className="h-full overflow-y-auto bg-bg-base p-6"><div className="mx-auto max-w-6xl space-y-6"><div><h1 className="text-xl font-semibold text-text-primary">Research Reliability</h1><p className="mt-1 text-sm text-text-muted">Select a research run from the workspace to inspect its claims. Run the offline benchmark below at any time.</p></div><VerificationBenchmark /></div></div>;
  }

  return (
    <div className="h-full overflow-y-auto bg-bg-base px-6 py-6 md:px-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs text-text-muted"><ShieldCheck className="h-4 w-4 text-accent" /> QUALITY CONTROL</div>
            <h1 className="mt-2 text-xl font-semibold text-text-primary">Research Reliability</h1>
            <p className="mt-1 text-sm text-text-muted">Claim-level evidence checks for {text(result?.company || result?.title, "this research run")}.</p>
          </div>
          <div className="rounded-md border border-border bg-bg-surface px-3 py-2 text-xs text-text-muted">Research ID <span className="ml-1 font-mono text-text-secondary">{researchId.slice(0, 8)}…</span></div>
        </div>

        <VerificationBenchmark />
        {loading && <div className="rounded-lg border border-border bg-bg-surface p-6 text-sm text-text-muted">Loading reliability results…</div>}
        {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-4 text-sm text-rose-300">{error}</div>}

        {!loading && !error && result && (
          <>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Metric icon={<ShieldCheck className="h-4 w-4" />} label="Passage-supported claims" value={claims.length ? `${counts.verified}/${claims.length}` : "—"} detail={verifiedRate === null ? "No claim verdicts recorded" : `${verifiedRate}% of extracted claims`} />
              <Metric icon={<AlertTriangle className="h-4 w-4" />} label="Needs review" value={String(counts.needs_review)} detail="Evidence exists; support is not established" />
              <Metric icon={<FileSearch className="h-4 w-4" />} label="Unsupported / conflicting" value={String(counts.unsupported + counts.conflicting)} detail={`${counts.unsupported} unsupported · ${counts.conflicting} conflicting`} />
              <Metric icon={<Activity className="h-4 w-4" />} label="Evidence records" value={String(evidenceCount)} detail="Evidence attached to the saved research result" />
            </div>

            {!verification && (
              <div className="rounded-lg border border-amber-500/25 bg-amber-500/5 p-4">
                <div className="text-sm font-medium text-amber-200">Critic verification data not found</div>
                <p className="mt-1 text-sm leading-6 text-text-muted">This saved run does not expose a structured critic verification result. The dashboard will not invent reliability scores from citation counts or agent completion status.</p>
              </div>
            )}

            <section className="overflow-hidden rounded-lg border border-border bg-bg-surface">
              <div className="flex items-center justify-between border-b border-border px-4 py-3">
                <div><h2 className="text-sm font-semibold text-text-primary">Claim verification</h2><p className="mt-0.5 text-xs text-text-muted">Passage support is not independent source authentication or factual accuracy.</p></div>
                <span className="text-xs text-text-muted">{claims.length} claims</span>
              </div>
              {claims.length === 0 ? (
                <div className="p-6 text-sm text-text-muted">No claim-level verification results are available for this run yet.</div>
              ) : (
                <div className="divide-y divide-border">
                  {claims.map((claim, index) => (
                    <article key={`${index}-${claim.claim.slice(0, 24)}`} className="space-y-3 p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3"><p className="max-w-4xl text-sm leading-6 text-text-primary">{claim.claim}</p><StatusPill status={claim.status} /></div>
                      <p className="text-xs leading-5 text-text-muted">{claim.reason}</p>
                      {claim.evidence.length > 0 && <div className="space-y-2">{claim.evidence.map((item, evidenceIndex) => (
                        <div key={evidenceIndex} className="rounded-md border border-border/70 bg-bg-base p-3">
                          <div className="text-xs font-medium text-text-secondary">{text(item.source || item.document, "Source details unavailable")}</div>
                          <p className="mt-1 text-xs leading-5 text-text-muted">{text(item.passage || item.content, "No passage was retained.")}</p>
                          {text(item.method) && <p className="mt-1 text-xs text-text-muted">{text(item.method)} · {text(item.support_status)} · {text(item.reason)}</p>}
                          {/^(https?:)\/\//i.test(text(item.url)) && <a className="mt-2 inline-block text-xs text-accent hover:underline" href={text(item.url)} target="_blank" rel="noreferrer">Open source</a>}
                        </div>
                      ))}</div>}
                    </article>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  );
}

function Metric({ icon, label, value, detail }: { icon: ReactNode; label: string; value: string; detail: string }) {
  return <div className="rounded-lg border border-border bg-bg-surface p-4"><div className="flex items-center gap-2 text-xs text-text-muted">{icon}{label}</div><div className="mt-3 text-2xl font-semibold tracking-tight text-text-primary">{value}</div><p className="mt-1 text-xs text-text-muted">{detail}</p></div>;
}

