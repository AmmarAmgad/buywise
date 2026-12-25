import { CRITERIA, budgetText, ruleText, sentence } from "../format";
import type { Answer, Criterion, Profile, Step } from "../types";
import { ComparisonTable } from "./ComparisonTable";
import { SourceLinks } from "./SourceLinks";
import { Steps } from "./Steps";

interface Props {
  profile?: Profile;
  recommendation?: Answer;
  steps: Step[];
  busy: boolean;
  onEdit: () => void;
}

export function Results({ profile, recommendation, steps, busy, onEdit }: Props) {
  return (
    <main>
      {profile && <Needs profile={profile} onEdit={onEdit} />}
      {recommendation ? (
        <Recommendation answer={recommendation} />
      ) : (
        <p className="empty muted">Your comparison will appear here, with a source for each fact.</p>
      )}
      {steps.length > 0 && <Steps steps={steps} busy={busy} />}
    </main>
  );
}

export function Needs({ profile, onEdit }: { profile: Profile; onEdit: () => void }) {
  const priorities = Object.keys(profile.priorities) as Criterion[];
  const items = [
    ["Budget", budgetText(profile)],
    ["Use", profile.uses.join(", ") || "Not given"],
    ["Must have", profile.must_haves.map(ruleText).join(", ") || "Nothing set"],
    ["Priorities", priorities.map((p) => CRITERIA[p]).join(", ") || "Not given"],
  ];
  if (profile.avoid.length) items.push(["Avoid", profile.avoid.join(", ")]);
  return (
    <section>
      <div className="between">
        <h2>Your needs</h2>
        <button type="button" onClick={onEdit}>
          Edit needs
        </button>
      </div>
      <dl className="needs">
        {items.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{sentence(value)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function Recommendation({ answer }: { answer: Answer }) {
  const { decision, columns, sources, conflicts, gaps } = answer;
  if (!decision) return null;
  const buying = decision.verdict === "buy" || decision.verdict === "buy_alternative";
  return (
    <>
      {/* The keys make a new verdict or a new set of laptops animate in. */}
      <section key={decision.headline} className={buying ? "verdict" : "verdict caution"}>
        <h1>{decision.headline}</h1>
        <ul>
          {decision.reasons.map((r) => (
            <li key={r.text}>
              {r.text} <SourceLinks factIds={r.fact_ids} sources={sources} />
            </li>
          ))}
        </ul>
        {decision.compromise && (
          <p>
            <strong>The compromise:</strong> {decision.compromise.text}{" "}
            <SourceLinks factIds={decision.compromise.fact_ids} sources={sources} />
          </p>
        )}
        {decision.notes.map((note) => (
          <p key={note}>{note}</p>
        ))}
      </section>
      <ComparisonTable
        key={columns.map((c) => c.variant_id).join()}
        columns={columns}
        sources={sources}
      />
      {conflicts.length + gaps.length > 0 && (
        <section>
          <h2>Conflicts and missing information</h2>
          <ul>
            {[...conflicts, ...gaps].map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
