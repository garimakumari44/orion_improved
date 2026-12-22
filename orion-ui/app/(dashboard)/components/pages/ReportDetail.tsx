"use client";

import { useRef, useState } from "react";
import { ArrowLeft, Download, Loader2 } from "lucide-react";
import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";

import type { ApiResearchResult } from "@/types/api";

interface ReportDetailProps {
  result: ApiResearchResult;
  reportTitle: string;
  onBack: () => void;
}

type RawRecord = Record<string, unknown>;

function asRecord(value: unknown): RawRecord {
  return value !== null &&
    typeof value === "object" &&
    !Array.isArray(value)
    ? value as RawRecord
    : {};
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "Not available";
  }

  if (typeof value === "string") {
    return value;
  }

  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }

  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function firstArray(...values: unknown[]): unknown[] {
  for (const value of values) {
    if (Array.isArray(value)) {
      return value;
    }
  }

  return [];
}

export function ReportDetail({
  result,
  reportTitle,
  onBack,
}: ReportDetailProps) {
  const reportRef = useRef<HTMLDivElement>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const report = asRecord(result.report);

  const sections = asArray(report.sections);

  const agents = firstArray(
    result.agent_results,
    result.executions,
    result.results,
  );

  const citations = firstArray(
    result.citations,
    result.sources,
  );

  const evidence = asArray(result.evidence);

  const documents = asArray(result.documents);

  const summary =
    typeof report.summary === "string"
      ? report.summary
      : typeof result.summary === "string"
        ? result.summary
        : "";

  const company =
    result.company ??
    result.title ??
    reportTitle;

  const ticker = result.ticker ?? "";

  async function handleExport() {
    if (!reportRef.current || exporting) {
      return;
    }

    try {
      setExporting(true);
      setExportError(null);

      const canvas = await html2canvas(reportRef.current, {
        scale: 2,
        useCORS: true,
        backgroundColor: "#ffffff",
        logging: false,
      });

      const pdf = new jsPDF("p", "mm", "a4");

      const pageWidth = pdf.internal.pageSize.getWidth();
      const pageHeight = pdf.internal.pageSize.getHeight();

      const imageHeight =
        (canvas.height * pageWidth) / canvas.width;

      const pagePixelHeight = Math.floor(
        (pageHeight * canvas.width) / pageWidth,
      );

      let offset = 0;
      let page = 0;

      while (offset < canvas.height) {
        const sliceHeight = Math.min(
          pagePixelHeight,
          canvas.height - offset,
        );

        const pageCanvas = document.createElement("canvas");
        pageCanvas.width = canvas.width;
        pageCanvas.height = sliceHeight;

        const context = pageCanvas.getContext("2d");

        if (!context) {
          throw new Error("Could not prepare PDF page.");
        }

        context.fillStyle = "#ffffff";
        context.fillRect(0, 0, pageCanvas.width, pageCanvas.height);

        context.drawImage(
          canvas,
          0,
          offset,
          canvas.width,
          sliceHeight,
          0,
          0,
          canvas.width,
          sliceHeight,
        );

        if (page > 0) {
          pdf.addPage();
        }

        const sliceMillimeters =
          (sliceHeight * pageWidth) / canvas.width;

        pdf.addImage(
          pageCanvas.toDataURL("image/png"),
          "PNG",
          0,
          0,
          pageWidth,
          sliceMillimeters,
        );

        offset += sliceHeight;
        page += 1;
      }

      const filename = String(company)
        .replace(/[^a-z0-9]+/gi, "-")
        .replace(/^-+|-+$/g, "")
        .toLowerCase();

      pdf.save(`${filename || "research-report"}.pdf`);
    } catch (error) {
      console.error("Report PDF export failed:", error);

      setExportError(
        error instanceof Error
          ? error.message
          : "Could not export this report.",
      );
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-6 py-6">

        <div className="flex items-center justify-between gap-4 mb-6">
          <button
            type="button"
            onClick={onBack}
            className="flex items-center gap-2 text-sm text-text-secondary hover:text-text-primary"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Reports
          </button>

          <button
            type="button"
            onClick={handleExport}
            disabled={exporting}
            className="flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm text-text-primary hover:bg-bg-elevated disabled:opacity-50"
          >
            {exporting ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Download className="w-4 h-4" />
            )}

            {exporting ? "Generating PDF..." : "Export PDF"}
          </button>
        </div>

        {exportError && (
          <div className="mb-4 rounded-lg border border-danger/30 bg-danger/5 px-4 py-3 text-sm text-danger">
            {exportError}
          </div>
        )}

        <div
          ref={reportRef}
          className="bg-white text-gray-900 p-8 rounded-lg space-y-8"
        >
          <header className="border-b border-gray-200 pb-6">
            <div className="text-xs uppercase tracking-widest text-gray-500 mb-3">
              Orion AI System · Equity Research
            </div>

            <h1 className="text-3xl font-semibold mb-2">
              {String(company)}
            </h1>

            {ticker && (
              <div className="text-sm text-gray-500">
                {ticker}
              </div>
            )}

            <div className="text-xs text-gray-400 mt-4">
              Saved research snapshot · No new research execution
            </div>
          </header>

          <section>
            <h2 className="text-xl font-semibold mb-3">
              Executive Summary
            </h2>

            {summary ? (
              <p className="text-sm leading-7 whitespace-pre-wrap">
                {summary}
              </p>
            ) : (
              <p className="text-sm text-gray-500">
                No executive summary was stored.
              </p>
            )}
          </section>

          <section>
            <h2 className="text-xl font-semibold mb-4">
              Research Analysis
            </h2>

            {sections.length > 0 ? (
              <div className="space-y-6">
                {sections.map((item, index) => {
                  const section = asRecord(item);

                  const title =
                    section.title ??
                    section.name ??
                    `Section ${index + 1}`;

                  const content =
                    section.content ??
                    section.body ??
                    section.text ??
                    section.analysis ??
                    section;

                  return (
                    <article
                      key={`section-${index}`}
                      className="border-b border-gray-200 pb-5"
                    >
                      <h3 className="font-semibold text-base mb-3">
                        {String(title)}
                      </h3>

                      <pre className="text-sm leading-6 whitespace-pre-wrap break-words font-sans">
                        {displayValue(content)}
                      </pre>
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className="text-sm text-gray-500">
                No report sections were stored.
              </p>
            )}
          </section>

          <section>
            <h2 className="text-xl font-semibold mb-4">
              Agent Execution Records ({agents.length})
            </h2>

            {agents.length > 0 ? (
              <div className="space-y-4">
                {agents.map((item, index) => {
                  const agent = asRecord(item);
                  const metadata = asRecord(agent.metadata);

                  const name =
                    metadata.agent_name ??
                    metadata.agent ??
                    metadata.executor_name ??
                    agent.agent_name ??
                    agent.agent ??
                    agent.task_id ??
                    `Agent ${index + 1}`;

                  return (
                    <details
                      key={`agent-${index}`}
                      className="border border-gray-200 rounded-md p-4"
                    >
                      <summary className="cursor-pointer font-medium text-sm">
                        {String(name)}
                        <span className="ml-2 text-xs text-gray-500">
                          {agent.success === true
                            ? "Successful"
                            : agent.success === false
                              ? "Failed"
                              : "Status unavailable"}
                        </span>
                      </summary>

                      <pre className="mt-4 text-xs leading-5 whitespace-pre-wrap break-words overflow-x-auto">
                        {displayValue(agent)}
                      </pre>
                    </details>
                  );
                })}
              </div>
            ) : (
              <p className="text-sm text-gray-500">
                No agent execution records were stored.
              </p>
            )}
          </section>

          <section>
            <h2 className="text-xl font-semibold mb-4">
              Evidence ({evidence.length})
            </h2>

            {evidence.length > 0 ? (
              <div className="space-y-3">
                {evidence.map((item, index) => (
                  <details
                    key={`evidence-${index}`}
                    className="border border-gray-200 rounded-md p-4"
                  >
                    <summary className="cursor-pointer text-sm font-medium">
                      Evidence record {index + 1}
                    </summary>

                    <pre className="mt-3 text-xs leading-5 whitespace-pre-wrap break-words">
                      {displayValue(item)}
                    </pre>
                  </details>
                ))}
              </div>
            ) : (
              <p className="text-sm text-gray-500">
                No evidence records were stored.
              </p>
            )}
          </section>

          <section>
            <h2 className="text-xl font-semibold mb-4">
              Citations and Verification ({citations.length})
            </h2>

            {citations.length > 0 ? (
              <div className="space-y-3">
                {citations.map((item, index) => {
                  const citation = asRecord(item);
                  const verification = asRecord(
                    citation.verification,
                  );

                  const source =
                    citation.source ??
                    citation.provider ??
                    "Unknown source";

                  const status =
                    verification.status ??
                    citation.status ??
                    "Not specified";

                  const url =
                    typeof citation.url === "string"
                      ? citation.url
                      : "";

                  return (
                    <article
                      key={`citation-${index}`}
                      className="border border-gray-200 rounded-md p-4"
                    >
                      <div className="flex flex-wrap justify-between gap-2 mb-2">
                        <span className="font-medium text-sm">
                          {String(source)}
                        </span>

                        <span className="text-xs text-gray-600">
                          Verification: {String(status)}
                        </span>
                      </div>

                      {citation.claim !== undefined && (
                        <p className="text-sm mb-2">
                          {displayValue(citation.claim)}
                        </p>
                      )}

                      {url && (
                        <p className="text-xs text-blue-700 break-all">
                          {url}
                        </p>
                      )}

                      <details className="mt-3">
                        <summary className="cursor-pointer text-xs text-gray-500">
                          Full citation record
                        </summary>

                        <pre className="mt-2 text-xs leading-5 whitespace-pre-wrap break-words">
                          {displayValue(citation)}
                        </pre>
                      </details>
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className="text-sm text-gray-500">
                No citation records were stored.
              </p>
            )}
          </section>

          <section>
            <h2 className="text-xl font-semibold mb-4">
              Documents ({documents.length})
            </h2>

            {documents.length > 0 ? (
              <pre className="text-xs leading-5 whitespace-pre-wrap break-words">
                {displayValue(documents)}
              </pre>
            ) : (
              <p className="text-sm text-gray-500">
                No document records were stored.
              </p>
            )}
          </section>

          <footer className="border-t border-gray-200 pt-4 text-xs text-gray-400">
            Generated from the persisted Orion research result.
            Source verification statuses are displayed as stored.
          </footer>
        </div>
      </div>
    </div>
  );
}