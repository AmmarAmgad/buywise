import { type FormEvent, useEffect, useRef, useState } from "react";
import { CRITERIA, needsText, ruleText } from "../format";
import type { Criterion, Profile, Rule } from "../types";

const STEPS = ["Category", "Budget", "Use", "Must-haves", "Priorities"] as const;
const TITLES = [
  ["What are you looking for?", "Only laptops are available for now."],
  ["What is your budget?", "In Egyptian pounds."],
  ["What will you use it for?", "Choose everything that applies."],
  ["What must it have?", "A laptop that fails one of these is never recommended. Skip what you don't need."],
  ["What matters most in your laptop?", "Choose up to three. They decide how products are scored."],
];
const USES = [
  "University or school",
  "Programming",
  "Office work",
  "Video editing",
  "Gaming",
  "Films and browsing",
];
const PRIORITIES: Criterion[] = ["speed", "weight", "storage", "battery", "screen", "price"];
const LIMITS: { label: string; attribute: string; op: Rule["op"]; choices: [string, string][] }[] = [
  {
    label: "Memory",
    attribute: "memory_gb",
    op: ">=",
    choices: [
      ["8", "At least 8 GB"],
      ["16", "At least 16 GB"],
      ["32", "At least 32 GB"],
    ],
  },
  {
    label: "Storage",
    attribute: "storage_gb",
    op: ">=",
    choices: [
      ["512", "At least 512 GB"],
      ["1024", "At least 1 TB"],
    ],
  },
  {
    label: "Weight",
    attribute: "weight_kg",
    op: "<=",
    choices: [
      ["1.5", "At most 1.5 kg"],
      ["1.8", "At most 1.8 kg"],
    ],
  },
];
const FEATURES: { label: string; rule: Rule }[] = [
  { label: "Windows included", rule: { attribute: "os", op: "contains", value: "Windows" } },
  { label: "NVIDIA RTX graphics", rule: { attribute: "gpu", op: "contains", value: "RTX" } },
];

const same = (a: Rule, b: Rule) =>
  a.attribute === b.attribute && a.op === b.op && a.value.toLowerCase() === b.value.toLowerCase();

interface Props {
  /** Needs already given, for example in the chat. */
  initial: Profile;
  busy: boolean;
  onSubmit: (profile: Profile) => void;
}

export function OptionsForm({ initial, busy, onSubmit }: Props) {
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<Profile>({ ...initial, category: "laptop" });
  const [otherUse, setOtherUse] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const [back, setBack] = useState(false);

  useEffect(() => {
    if (moved.current) heading.current?.focus();
  }, [step]);

  function change(part: Partial<Profile>) {
    setDraft((d) => ({ ...d, ...part }));
  }

  function go(to: number) {
    moved.current = true;
    setBack(to < step);
    setStep(to);
  }

  function withOtherUse(): Profile {
    const extra = otherUse.trim();
    if (!extra || draft.uses.includes(extra)) return draft;
    return { ...draft, uses: [...draft.uses, extra] };
  }

  const budget = draft.budget_egp ?? draft.budget_max_egp;
  const complete = [true, !!budget, withOtherUse().uses.length > 0, true, true];

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!complete[step]) return;
    const profile = withOtherUse();
    setDraft(profile);
    setOtherUse("");
    if (step < STEPS.length - 1) go(step + 1);
    else onSubmit(profile);
  }

  return (
    <main className="options">
      <ol className="progress" aria-label="Steps">
        {STEPS.map((name, i) => (
          <li
            key={name}
            className={i <= step ? "done" : undefined}
            aria-current={i === step ? "step" : undefined}
          >
            {name}
          </li>
        ))}
      </ol>
      <form onSubmit={submit}>
        <div key={step} className={back ? "step back" : "step"}>
          <div>
            <h1 ref={heading} tabIndex={-1}>
              {TITLES[step][0]}
            </h1>
            <p className="muted">{TITLES[step][1]}</p>
          </div>
          {step === 0 && <Category />}
          {step === 1 && (
            <div className="stack">
              <div className="field">
                <label htmlFor="budget">Budget in EGP</label>
                <input
                  id="budget"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={10000000}
                  step={1}
                  required
                  value={budget ?? ""}
                  onChange={(e) =>
                    change({ budget_egp: Number(e.target.value) || null, budget_max_egp: null })
                  }
                />
              </div>
              <Choice
                label="It can stretch by up to 10%"
                checked={draft.budget_flexible}
                onChange={(on) => change({ budget_flexible: on, budget_max_egp: null, budget_egp: budget })}
              />
            </div>
          )}
          {step === 2 && (
            <div className="stack">
              <div className="choices">
                {[...new Set([...USES, ...draft.uses])].map((use) => (
                  <Choice
                    key={use}
                    label={use}
                    checked={draft.uses.includes(use)}
                    onChange={(on) =>
                      change({ uses: on ? [...draft.uses, use] : draft.uses.filter((u) => u !== use) })
                    }
                  />
                ))}
              </div>
              <div className="field">
                <label htmlFor="other">Something else</label>
                <input
                  id="other"
                  type="text"
                  maxLength={100}
                  value={otherUse}
                  onChange={(e) => setOtherUse(e.target.value)}
                />
              </div>
            </div>
          )}
          {step === 3 && (
            <MustHaves rules={draft.must_haves} onChange={(must_haves) => change({ must_haves })} />
          )}
          {step === 4 && (
            <Priorities
              chosen={draft.priorities}
              onChange={(priorities) => change({ priorities })}
            />
          )}
        </div>
        {step > 0 && (
          <section className="so-far">
            <h2>Your answers so far</h2>
            <p>{needsText(withOtherUse())}</p>
          </section>
        )}
        <div className="between">
          {step > 0 ? (
            <button type="button" onClick={() => go(step - 1)}>
              Back
            </button>
          ) : (
            <span />
          )}
          <button type="submit" className="primary" disabled={!complete[step] || busy}>
            {step < STEPS.length - 1 ? "Next" : "See results"}
          </button>
        </div>
      </form>
    </main>
  );
}

interface ChoiceProps {
  label: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (on: boolean) => void;
}

function Choice({ label, checked, disabled, onChange }: ChoiceProps) {
  return (
    <label className="choice">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  );
}

function Category() {
  return (
    <div className="choices">
      <label className="choice">
        <input type="radio" name="category" checked readOnly />
        Laptop
      </label>
      {["Phone", "Headphones", "Monitor"].map((name) => (
        <label key={name} className="choice">
          <input type="radio" name="category" disabled />
          <span>
            {name}
            <span className="muted small">Not available yet</span>
          </span>
        </label>
      ))}
    </div>
  );
}

function MustHaves({ rules, onChange }: { rules: Rule[]; onChange: (rules: Rule[]) => void }) {
  const listed = (rule: Rule) =>
    LIMITS.some((l) => l.attribute === rule.attribute && l.op === rule.op) ||
    FEATURES.some((f) => same(f.rule, rule));
  // Requirements set in the chat that have no control here can still be removed.
  const others = rules.filter((r) => !listed(r));
  const remove = (rule: Rule) => onChange(rules.filter((r) => r !== rule));

  return (
    <div className="stack">
      <div className="choices">
        {LIMITS.map(({ label, attribute, op, choices }) => {
          const current = rules.find((r) => r.attribute === attribute && r.op === op);
          const known = !current || choices.some(([value]) => value === current.value);
          return (
            <div key={attribute} className="field">
              <label htmlFor={attribute}>{label}</label>
              <select
                id={attribute}
                value={current?.value ?? ""}
                onChange={(e) => {
                  const rest = rules.filter((r) => r !== current);
                  const value = e.target.value;
                  onChange(value ? [...rest, { attribute, op, value }] : rest);
                }}
              >
                <option value="">Any</option>
                {!known && <option value={current.value}>{ruleText(current)}</option>}
                {choices.map(([value, text]) => (
                  <option key={value} value={value}>
                    {text}
                  </option>
                ))}
              </select>
            </div>
          );
        })}
      </div>
      <div className="choices">
        {FEATURES.map(({ label, rule }) => {
          const current = rules.find((r) => same(r, rule));
          return (
            <Choice
              key={label}
              label={label}
              checked={!!current}
              onChange={(on) => (on ? onChange([...rules, rule]) : current && remove(current))}
            />
          );
        })}
        {others.map((rule) => (
          <Choice key={ruleText(rule)} label={ruleText(rule)} checked onChange={() => remove(rule)} />
        ))}
      </div>
    </div>
  );
}

interface PrioritiesProps {
  chosen: Profile["priorities"];
  onChange: (priorities: Profile["priorities"]) => void;
}

function Priorities({ chosen, onChange }: PrioritiesProps) {
  const names = Object.keys(chosen) as Criterion[];
  const full = names.length >= 3;
  return (
    <div className="choices">
      {[...new Set([...PRIORITIES, ...names])].map((name) => (
        <Choice
          key={name}
          label={CRITERIA[name]}
          checked={name in chosen}
          disabled={full && !(name in chosen)}
          onChange={(on) => {
            const { [name]: _, ...rest } = chosen;
            onChange(on ? { ...rest, [name]: "high" } : rest);
          }}
        />
      ))}
    </div>
  );
}
