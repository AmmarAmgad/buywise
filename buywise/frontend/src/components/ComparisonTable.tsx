import { useState } from "react";
import type { Cell, Claim, Column, Sources } from "../types";
import { SourceLinks } from "./SourceLinks";

const MAIN_ROWS = ["Processor speed", "Memory", "Storage", "Weight", "Warranty"];

export function ComparisonTable({ columns, sources }: { columns: Column[]; sources: Sources }) {
  const [showAll, setShowAll] = useState(false);
  const all = [...new Set(columns.flatMap((c) => Object.keys(c.rows)))];
  const rows = showAll ? [...MAIN_ROWS, ...all.filter((r) => !MAIN_ROWS.includes(r))] : MAIN_ROWS;
  const mark = (c: Column) => (c.chosen ? "chosen" : undefined);

  return (
    <section>
      <div className="table" tabIndex={0} role="region" aria-label="Comparison table">
        <table style={{ minWidth: 130 + columns.length * 190 }}>
          <thead>
            <tr>
              <th scope="col">Compare</th>
              {columns.map((c) => (
                <th key={c.variant_id} scope="col" className={mark(c)}>
                  {c.name}
                  <span className="muted small">{c.configuration}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Price</th>
              {columns.map((c) => (
                <td key={c.variant_id} className={mark(c)}>
                  {c.url ? (
                    <a href={c.url} target="_blank" rel="noreferrer">
                      {c.price.text}
                    </a>
                  ) : (
                    c.price.text
                  )}
                  <span className="muted small">{c.price_note}</span>
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">Budget</th>
              {columns.map((c) => (
                <td key={c.variant_id} className={mark(c)}>
                  {c.status === "over_budget" ? <strong>{c.budget}</strong> : c.budget}
                </td>
              ))}
            </tr>
            {columns.some((c) => c.checks.length) && (
              <tr>
                <th scope="row">Must-haves</th>
                {columns.map((c) => (
                  <td key={c.variant_id} className={mark(c)}>
                    {c.checks.length
                      ? c.checks.map((x) => (
                          <strong key={x} className="line">
                            {x}
                          </strong>
                        ))
                      : "All met"}
                  </td>
                ))}
              </tr>
            )}
            {rows.map((row) => (
              <tr key={row} className={MAIN_ROWS.includes(row) ? undefined : "extra"}>
                <th scope="row">{row}</th>
                {columns.map((c) => (
                  <td key={c.variant_id} className={mark(c)}>
                    <Value cell={c.rows[row]} sources={sources} />
                  </td>
                ))}
              </tr>
            ))}
            <tr>
              <th scope="row">Fit score</th>
              {columns.map((c) => (
                <td key={c.variant_id} className={mark(c)}>
                  {c.disqualified || c.score === null ? (
                    "Disqualified"
                  ) : (
                    <strong>{c.score} of 100</strong>
                  )}
                </td>
              ))}
            </tr>
            <Notes title="Strengths" field="strengths" columns={columns} sources={sources} />
            <Notes title="Trade-offs" field="tradeoffs" columns={columns} sources={sources} />
          </tbody>
        </table>
      </div>
      <div className="below-table">
        <p className="muted small">
          The fit score shows how well a laptop matches your needs. It is not a product rating.
          Select a value to open its source.
        </p>
        <button type="button" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
          {showAll ? "Show fewer specifications" : "Show all specifications"}
        </button>
      </div>
    </section>
  );
}

function Value({ cell, sources }: { cell?: Cell; sources: Sources }) {
  if (!cell) return <>Not verified</>;
  const source = cell.fact_id ? sources[cell.fact_id] : undefined;
  if (!source?.url) return <>{cell.text}</>;
  return (
    <a href={source.url} target="_blank" rel="noreferrer" title={`Source: ${source.publisher}`}>
      {cell.text}
    </a>
  );
}

interface NotesProps {
  title: string;
  field: "strengths" | "tradeoffs";
  columns: Column[];
  sources: Sources;
}

function Notes({ title, field, columns, sources }: NotesProps) {
  if (!columns.some((c) => c[field].length)) return null;
  return (
    <tr>
      <th scope="row">{title}</th>
      {columns.map((c) => (
        <td key={c.variant_id} className={c.chosen ? "chosen" : undefined}>
          {c[field].map((claim: Claim) => (
            <span key={claim.text} className="line">
              {claim.text} <SourceLinks factIds={claim.fact_ids} sources={sources} />
            </span>
          ))}
        </td>
      ))}
    </tr>
  );
}
