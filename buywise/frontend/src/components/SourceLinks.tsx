import { dateText } from "../format";
import type { Sources } from "../types";

/** Links to the pages that support a claim. Several facts from one page share one link. */
export function SourceLinks({ factIds, sources }: { factIds: string[]; sources: Sources }) {
  const pages = new Map(
    factIds
      .map((id) => sources[id])
      .filter((s) => s?.url)
      .map((s) => [s.url, s]),
  );
  if (pages.size === 0) return null;
  return (
    <span className="sources">
      {[...pages.values()].map((s) => (
        <a
          key={s.url}
          href={s.url}
          target="_blank"
          rel="noreferrer"
          title={`${s.title || s.publisher}${s.checked ? `, checked ${dateText(s.checked)}` : ""}`}
        >
          {s.publisher}
        </a>
      ))}
    </span>
  );
}
