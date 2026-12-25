import type { Step } from "../types";

/** Shows what each agent and code check did, so the pattern can be explained. */
export function Steps({ steps, busy }: { steps: Step[]; busy: boolean }) {
  return (
    <details className="steps">
      <summary>
        How this was decided
        <span className="muted small">
          {busy ? "In progress" : `${steps.length} steps for your latest message`}
        </span>
      </summary>
      <ol>
        {steps.map((step, i) => (
          <li key={i}>
            <strong>{step.agent}</strong>
            <span className="muted small">
              {step.model ? `${step.model}${step.cached ? ", saved reply" : ""}` : "Code, no AI"}
            </span>
            <p>{step.title}</p>
            {step.details.length > 0 && (
              <ul className="small muted">
                {step.details.map((detail, j) => (
                  <li key={j}>{detail}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
