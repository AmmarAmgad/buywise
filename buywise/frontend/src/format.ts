import type { Criterion, Profile, Rule } from "./types";

export const CRITERIA: Record<Criterion, string> = {
  speed: "Processor speed",
  weight: "Light weight",
  storage: "Storage space",
  battery: "Battery capacity",
  screen: "Screen size",
  memory: "Memory",
  price: "Lower price",
};

const ATTRIBUTES: Record<string, [name: string, unit: string]> = {
  memory_gb: ["memory", "GB"],
  storage_gb: ["storage", "GB"],
  weight_kg: ["weight", "kg"],
  battery_wh: ["battery", "Wh"],
  screen_inches: ["screen", "inches"],
  cpu_speed: ["processor speed", "samples per minute"],
  refresh_hz: ["refresh rate", "Hz"],
  brightness_nits: ["brightness", "nits"],
  os: ["operating system", ""],
  cpu: ["processor", ""],
  gpu: ["graphics", ""],
};
const OPERATORS = { ">=": "at least", "<=": "at most", "==": "", contains: "" };

export function ruleText(rule: Rule): string {
  const [name, unit] = ATTRIBUTES[rule.attribute] ?? [rule.attribute, ""];
  const value = [OPERATORS[rule.op], rule.value, unit].filter(Boolean).join(" ");
  return sentence(`${name}: ${value}`);
}

/** The needs in one line, such as "Laptop, 40,000 EGP, flexible, Programming". */
export function needsText(profile: Profile): string {
  const parts = [
    profile.category ?? "",
    profile.budget_egp || profile.budget_max_egp ? budgetText(profile) : "",
    ...profile.uses,
    ...profile.must_haves.map(ruleText),
    ...(Object.keys(profile.priorities) as Criterion[]).map((c) => CRITERIA[c]),
  ];
  return sentence(parts.filter(Boolean).join(", "));
}

export function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function budgetText(profile: Profile): string {
  if (profile.budget_egp) {
    const limit = profile.budget_max_egp
      ? `, up to ${profile.budget_max_egp.toLocaleString("en")}`
      : profile.budget_flexible
        ? ", flexible"
        : "";
    return `${profile.budget_egp.toLocaleString("en")} EGP${limit}`;
  }
  return profile.budget_max_egp
    ? `At most ${profile.budget_max_egp.toLocaleString("en")} EGP`
    : "Not given";
}

export function dateText(isoDate: string): string {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
