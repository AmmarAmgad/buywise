"""The orchestrator pattern: every agent returns here, and code picks the next step.

User -> Orchestrator -> needs more detail?  -> one question
                     -> outside our scope?  -> decline
                     -> fact question       -> Research -> code check -> answer
                     -> recommend / compare -> Research -> Comparison -> Critic -> code check
                                                             ^____ revise, at most 2 ____|
"""

import logging
import sqlite3
from collections.abc import Callable
from datetime import date

from app import config
from app.agents.comparison import ComparisonOutput, run_comparison
from app.agents.critic import CriticOutput, run_critic
from app.agents.llm import LLM, LLMError, Reply
from app.agents.orchestrator import Plan, run_orchestrator
from app.agents.research import run_fact_answer, run_research, to_claims
from app.graph.evidence import (
    EvidenceBuilder,
    EvidencePack,
    Finding,
    budget_text,
    describe_laptops,
    os_text,
    show_value,
    warranty_text,
)
from app.graph.result import Answer, Cell, Column, Decision, Step
from app.guardrails.untrusted import screen_passages
from app.guardrails.verdict import VerdictCheck, check_verdict
from app.models import Claim, Laptop, Passage, UserProfile
from app.tools.claims import RemovedClaim, validate_claims
from app.tools.documents import COLLECTION, search_documents
from app.tools.products import Candidate, assess, load_laptops, search_products
from app.tools.requirements import describe
from app.tools.scoring import DEFAULT_PRIORITIES, is_close_call, score_products

log = logging.getLogger("buywise.workflow")

NOT_YET = {"phone": "Phones", "headphones": "Headphones", "monitor": "Monitors"}
CRITERION_NAMES = {
    "speed": "processor speed",
    "weight": "light weight",
    "storage": "storage space",
    "battery": "battery capacity",
    "screen": "screen size",
    "memory": "memory",
    "price": "lower price",
}
STATUS_TEXT = {
    "match": "match",
    "unverified": "unverified, a must-have can't be checked",
    "over_budget": "over_budget",
    "fails_must_have": "fails_must_have",
    "no_current_price": "no_current_price",
}
TABLE_ROWS = {
    "Processor": "cpu",
    "Processor speed": "cpu_speed",
    "Memory": "memory_gb",
    "Storage": "storage_gb",
    "Graphics": "gpu",
    "Weight": "weight_kg",
    "Battery": "battery_wh",
    "Screen size": "screen_inches",
    "Resolution": "resolution",
    "Panel": "panel",
    "Brightness": "brightness_nits",
    "Refresh rate": "refresh_hz",
}


def join_words(items: list[str], last: str = "and") -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {last} {items[-1]}"


def needs_text(profile: UserProfile) -> str:
    budget = "not given"
    if profile.budget_egp:
        kind = "flexible" if profile.budget_flexible else "firm"
        budget = f"{profile.budget_egp:,} EGP, {kind}, limit {profile.spending_limit:,} EGP"
    elif profile.budget_max_egp:
        budget = f"at most {profile.budget_max_egp:,} EGP"
    priorities = ", ".join(f"{CRITERION_NAMES[c]} ({i})" for c, i in profile.priorities.items())
    return "\n".join(
        [
            f"- Budget: {budget}",
            f"- Uses: {', '.join(profile.uses) or 'not given'}",
            f"- Must-haves: {', '.join(describe(r) for r in profile.must_haves) or 'none'}",
            f"- Priorities: {priorities or 'not given'}",
            f"- Avoid: {', '.join(profile.avoid) or 'nothing'}",
        ]
    )


def fallback_terms(profile: UserProfile) -> list[str]:
    """What to look up when the plan names nothing, so documents are always searched."""
    criteria = [c for c in profile.priorities or DEFAULT_PRIORITIES if c != "price"]
    # Prices come from the catalog. Upgrades are only described in the documents.
    return [*(CRITERION_NAMES[c] for c in criteria[:3]), "memory slots"]


def missing_question(plan: Plan, profile: UserProfile) -> str | None:
    """One question for what the request lacks, or None."""
    if plan.intent == "recommend":
        if profile.category is None:
            return "What kind of product are you looking for? For now I can help with laptops."
        no_budget = profile.spending_limit is None
        if no_budget and not profile.uses:
            return "What is your budget in EGP, and what will you mainly use the laptop for?"
        if no_budget:
            return "What is your budget in EGP?"
        if not profile.uses:
            return "What will you mainly use the laptop for?"
    if plan.intent == "compare" and len(plan.laptop_ids) < 2 and not plan.unknown_products:
        return "Which laptops should I compare? Name at least two."
    if plan.intent == "should_i_buy" and not plan.laptop_ids and not plan.unknown_products:
        return "Which laptop are you thinking of buying?"
    if plan.intent in ("compare", "should_i_buy") and not (profile.uses or profile.priorities):
        return "What will you mainly use the laptop for?"
    return None


class Workflow:
    def __init__(
        self,
        connection: sqlite3.Connection,
        store,
        llm: LLM,
        today: date | None = None,
        on_step: Callable[[Step], None] | None = None,
        collection: str = COLLECTION,
    ) -> None:
        self.collection = collection
        self.db = connection
        self.store = store
        self.llm = llm
        self.laptops = load_laptops(connection, today or date.today())
        self.names = EvidenceBuilder(self.laptops).names
        self.on_step = on_step
        self.steps: list[Step] = []
        self.recommended: str | None = None

    # Entry points

    def answer(
        self,
        message: str,
        history: list[tuple[str, str]],
        profile: UserProfile,
        recommended: str | None = None,
    ) -> Answer:
        """Handle one chat message. `recommended` is the laptop we last said to buy."""
        self.recommended = recommended
        self.steps = []
        try:
            plan, profile, reply = run_orchestrator(
                self.llm, message, history, profile, self.laptops
            )
            self._log_plan(plan, profile, reply)
            return self._route(plan, profile, history)
        except LLMError as error:
            return self._finish(Answer(kind="error", text=str(error), profile=profile))

    def recommend(self, profile: UserProfile) -> Answer:
        """Handle needs that are already structured, so no orchestrator call is needed."""
        self.steps = []
        plan = Plan(intent="recommend", category="laptop")
        self._step("Orchestrator", "Used your chosen options", needs_text(profile).split("\n"))
        try:
            question = missing_question(plan, profile)
            if question:
                return self._finish(Answer(kind="question", text=question, profile=profile))
            return self._recommend(plan, profile)
        except LLMError as error:
            return self._finish(Answer(kind="error", text=str(error), profile=profile))

    # Routing

    def _route(self, plan: Plan, profile: UserProfile, history: list[tuple[str, str]]) -> Answer:
        out = plan.category in ("phone", "headphones", "monitor", "other_product", "not_shopping")
        if plan.intent == "out_of_scope" or out:
            return self._decline(plan, profile)
        if plan.unknown_products and not (plan.intent == "compare" and len(plan.laptop_ids) > 1):
            return self._not_in_library(plan, profile)
        question = missing_question(plan, profile)
        if question:
            self._step("Orchestrator", "Asked for a missing detail", [question])
            return self._finish(Answer(kind="question", text=question, profile=profile))
        if plan.intent == "fact":
            return self._fact(plan, profile, history)
        return self._recommend(plan, profile)

    def _decline(self, plan: Plan, profile: UserProfile) -> Answer:
        if plan.category in NOT_YET:
            text = (
                f"{NOT_YET[plan.category]} are not available yet. For now I can only help with "
                "laptops sold in Egypt. Tell me your budget and what you need a laptop for."
            )
        else:
            text = (
                "I can only help with choosing a laptop sold in Egypt. "
                "Tell me your budget and what you will use it for."
            )
        self._step("Scope check", "Declined: outside the supported categories", [plan.category])
        return self._finish(Answer(kind="declined", text=text, profile=profile))

    def _not_in_library(self, plan: Plan, profile: UserProfile) -> Answer:
        names = join_words(plan.unknown_products)
        self._step("Research", "Searched the catalog", [f"Not in our sources: {names}"])
        text = (
            f"I can't verify anything about {names}, because it is not in our sources. "
            f"I can check {len(self.laptops)} laptops, "
            f"including the {self.laptops[0].name} and the {self.laptops[-1].name}."
        )
        return self._finish(Answer(kind="fact", text=text, profile=profile))

    # Fact question

    def _fact(self, plan: Plan, profile: UserProfile, history: list[tuple[str, str]]) -> Answer:
        laptops = [x for x in self.laptops if x.variant_id in plan.laptop_ids] or self.laptops
        named = laptops if plan.laptop_ids else []
        recommended = ""
        if plan.asks_why and self.recommended:
            # Explaining a choice needs the facts of both laptops.
            recommended = self.names[self.recommended]
            wanted = {*plan.laptop_ids, self.recommended}
            laptops = [x for x in self.laptops if x.variant_id in wanted]
        builder = EvidenceBuilder(self.laptops)
        for laptop in laptops:
            builder.add_laptop(laptop)
        if len(laptops) <= config.MAX_CANDIDATES:
            # Lets a question such as "why not this one?" use the checks and scores.
            candidates = [assess(x, profile) for x in laptops]
            builder.add_assessment(candidates, score_products(candidates, profile), profile)
        self._search(builder, [plan.question, *plan.search_terms], named)
        pack = builder.pack
        earlier = "\n".join(f"{role}: {text}" for role, text in history[-4:])
        output, reply = run_fact_answer(
            self.llm, plan.question, earlier, pack, laptops, self.names, recommended
        )
        self._step(
            "Research",
            "Found an answer in the sources" if output.answered else "Found no answer",
            [f"Not covered by our sources: {x}" for x in output.not_found],
            reply,
        )
        claims, removed = self._check_claims(to_claims(output.claims), pack)
        self._log_claim_check(len(claims), removed)
        missing = join_words(output.not_found[:3]) if output.not_found else "that"
        if output.answered and claims:
            text = " ".join(c.text for c in claims)
            if output.not_found:
                text += f" I can't verify {missing} from our sources."
        else:
            text = f"I can't verify {missing} from our sources, so I won't guess."
            if claims:
                text += f" What I can confirm: {claims[0].text}"
        asked = {f for c in claims for f in c.fact_ids}
        about_price = any(i.startswith("P") for i in asked)
        return self._finish(
            Answer(
                kind="fact",
                text=text,
                profile=profile,
                claims=claims,
                removed=removed,
                conflicts=pack.conflicts if plan.laptop_ids and about_price else [],
                sources={i: pack.sources[i] for i in pack.sources if i in asked},
            )
        )

    # Recommendation or comparison

    def _choose_candidates(self, plan: Plan, profile: UserProfile) -> list[Candidate]:
        found = search_products(self.laptops, profile)
        scores = {s.variant_id: s.score or 0 for s in score_products(found, profile)}
        named = [c for c in found if c.laptop.variant_id in plan.laptop_ids]
        if plan.intent == "compare":
            return named[: config.MAX_CANDIDATES]
        rest = [c for c in found if c not in named]
        usable = sorted(
            (c for c in rest if c.status in ("match", "unverified")),
            key=lambda c: (c.status != "match", -scores[c.laptop.variant_id]),
        )
        misses = [c for c in rest if c.status in ("over_budget", "no_current_price")]
        failing = [c for c in rest if c.status == "fails_must_have"]
        # Keep a place for the nearest miss, so the trade-off stays visible.
        chosen = named + usable[: config.MAX_CANDIDATES - 1 - len(named)]
        chosen += (misses or failing)[: 1 if usable else 2]
        return (chosen or failing)[: config.MAX_CANDIDATES]

    def _recommend(self, plan: Plan, profile: UserProfile) -> Answer:
        candidates = self._choose_candidates(plan, profile)
        scores = score_products(candidates, profile)
        laptops = [c.laptop for c in candidates]
        builder = EvidenceBuilder(self.laptops)
        for laptop in laptops:
            builder.add_laptop(laptop)
        builder.add_assessment(candidates, scores, profile)
        self._step(
            "Tools",
            f"Checked {len(self.laptops)} laptops and kept {len(candidates)}",
            [f"{self.names[c.laptop.variant_id]}: {self._status_line(c)}" for c in candidates],
        )
        terms = [t for t in plan.search_terms if t.strip()] or fallback_terms(profile)
        self._search(builder, terms, laptops)
        pack = builder.pack
        needs = needs_text(profile)

        research, reply = run_research(self.llm, needs, pack, laptops, self.names)
        removed: list[RemovedClaim] = []
        for item in research.findings:
            claim = to_claims([item])[0]
            kept, dropped = self._check_claims([claim], pack)
            removed += dropped
            if pack.candidate(item.laptop_id):
                pack.findings += [Finding(variant_id=item.laptop_id, claim=c) for c in kept]
        self._step(
            "Research",
            f"Picked {len(pack.findings)} findings from the documents",
            [f.claim.text for f in pack.findings]
            + [f"Not covered by our sources: {x}" for x in research.not_found],
            reply,
        )

        asked_about = plan.laptop_ids[0] if plan.intent == "should_i_buy" else None
        evidence = self._evidence_with_status(pack, laptops)
        issues: list[str] = []
        for revision in range(config.MAX_REVISIONS + 1):
            comparison, notes = self._compare(needs, evidence, pack, issues)
            removed += notes
            critic, verdict = self._criticise(
                needs, asked_about, evidence, pack, comparison, issues
            )
            issues = [*critic.issues] if critic.needs_revision else []
            if verdict.revise:
                issues.append(verdict.revise)
            if not issues:
                break
            if revision < config.MAX_REVISIONS:
                self._step("Orchestrator", "Sent the comparison back for revision", issues)
        decision, dropped = self._decide(critic, verdict, pack, scores, plan, bool(issues))
        removed += dropped
        columns = self._columns(pack, comparison, decision)
        used = {i for c in columns for x in c.strengths + c.tradeoffs for i in x.fact_ids}
        used |= {
            i for c in columns for i in [c.price.fact_id, *(r.fact_id for r in c.rows.values())]
        }
        claims = decision.reasons + ([decision.compromise] if decision.compromise else [])
        used |= {i for c in claims for i in c.fact_ids}
        self._log_claim_check(
            len(claims) + sum(len(c.strengths) + len(c.tradeoffs) for c in columns), removed
        )
        return self._finish(
            Answer(
                kind="recommendation",
                text=self._chat_text(plan, decision, columns),
                profile=profile,
                decision=decision,
                columns=columns,
                claims=claims,
                conflicts=pack.conflicts,
                gaps=pack.gaps,
                sources={i: s for i, s in pack.sources.items() if i in used},
                removed=removed,
            )
        )

    def _status_line(self, candidate: Candidate) -> str:
        parts = []
        if candidate.status != "over_budget":
            parts.append(STATUS_TEXT[candidate.status].replace("_", " "))
        if candidate.price.difference_egp is not None:
            parts.append(budget_text(candidate))
        return ", ".join(parts)

    def _evidence_with_status(self, pack: EvidencePack, laptops: list[Laptop]) -> str:
        status = "\n".join(
            f"- {c.laptop.variant_id}: status {STATUS_TEXT[c.status]}" for c in pack.candidates
        )
        return f"{describe_laptops(pack, laptops, self.names)}\n\nStatus set by code:\n{status}"

    def _compare(
        self, needs: str, evidence: str, pack: EvidencePack, issues: list[str]
    ) -> tuple[ComparisonOutput, list[RemovedClaim]]:
        findings = "\n".join(
            f"- {f.variant_id}: {f.claim.text} [{', '.join(f.claim.fact_ids)}]"
            for f in pack.findings
        )
        output, reply = run_comparison(self.llm, needs, evidence, findings, issues)
        removed: list[RemovedClaim] = []
        output.laptops = [x for x in output.laptops if pack.candidate(x.laptop_id)]
        for notes in output.laptops:
            for field in ("strengths", "tradeoffs"):
                claims = to_claims(getattr(notes, field))
                # A finding from a document counts as a source for its own laptop.
                kept, dropped = self._check_claims(claims, pack, notes.laptop_id)
                setattr(notes, field, kept)
                removed += dropped
        self._step(
            "Comparison",
            f"Compared {len(output.laptops)} laptops for your needs",
            [
                f"{self.names[s.variant_id]}: "
                + ("disqualified" if s.score is None else f"fit score {s.score:g} of 100")
                for s in pack.scores
            ],
            reply,
        )
        return output, removed

    def _criticise(
        self,
        needs: str,
        asked_about: str | None,
        evidence: str,
        pack: EvidencePack,
        comparison: ComparisonOutput,
        issues: list[str],
    ) -> tuple[CriticOutput, VerdictCheck]:
        lines = []
        for notes in comparison.laptops:
            lines.append(f"{notes.laptop_id}:")
            lines += [f"  + {c.text} [{', '.join(c.fact_ids)}]" for c in notes.strengths]
            lines += [f"  - {c.text} [{', '.join(c.fact_ids)}]" for c in notes.tradeoffs]
        if issues:
            lines += ["", "This is a revised comparison. It was sent back for:"] + issues
        output, reply = run_critic(self.llm, needs, asked_about or "", evidence, "\n".join(lines))
        check = check_verdict(output.verdict, output.laptop_id, asked_about, pack)
        name = self.names.get(output.laptop_id or "", "no laptop")
        details = [f"Problem found: {i}" for i in output.issues]
        if check.lowered:
            details.append(f"Code check changed the verdict: {check.lowered}")
        self._step(
            "Decision & Critic",
            f"Verdict: {output.verdict.replace('_', ' ').replace('dont', 'do not')} ({name})",
            details,
            reply,
        )
        return output, check

    def _decide(
        self,
        critic: CriticOutput,
        check: VerdictCheck,
        pack: EvidencePack,
        scores,
        plan: Plan,
        unresolved: bool,
    ) -> tuple[Decision, list[RemovedClaim]]:
        candidate = pack.candidate(check.variant_id)
        name = self.names.get(check.variant_id or "", "")
        about = check.variant_id if candidate else None
        lowered = check.verdict != critic.verdict and check.lowered
        reasons, removed = self._check_claims(to_claims(critic.reasons), pack, about)
        compromise = None
        if critic.compromise:
            kept, dropped = self._check_claims(to_claims([critic.compromise]), pack, about)
            compromise = kept[0] if kept else None
            if compromise and any(set(compromise.fact_ids) == set(r.fact_ids) for r in reasons):
                compromise = None  # The same fact can't be both a reason and a drawback.
            removed += dropped
        if lowered:
            # The critic argued for a verdict that no longer stands.
            reasons, compromise = [], None

        headline = {
            "buy": f"Buy the {name}",
            "buy_alternative": f"Buy the {name} instead",
            "dont_buy": f"Don't buy the {name}" if name else "Don't buy any of these",
            "not_enough_evidence": "Not enough evidence to recommend a laptop",
        }[check.verdict]
        if check.verdict == "dont_buy" and plan.intent == "recommend":
            headline = "Don't buy yet: nothing in our sources fits your needs"

        notes = [check.lowered] if lowered else []
        if plan.unverifiable_wishes:
            wishes = join_words(plan.unverifiable_wishes, "or")
            notes.append(f"I can't verify {wishes} from our sources, so I used sourced specs only.")
        if plan.unknown_products:
            notes.append(f"Not in our sources: {join_words(plan.unknown_products)}.")
        notes += [f"I could not check this requirement: {r}." for r in plan.ignored_rules]
        bought = check.verdict in ("buy", "buy_alternative")
        ranked = [s for s in scores if (c := pack.candidate(s.variant_id)) and c.status == "match"]
        if bought and candidate:
            if candidate.price.status == "within_flexible_budget":
                notes.append(f"It is {budget_text(candidate)}.")
            if is_close_call(ranked) and check.variant_id in [s.variant_id for s in ranked[:2]]:
                other = next(s for s in ranked[:2] if s.variant_id != check.variant_id)
                notes.append(
                    f"This is a close call with the {self.names[other.variant_id]}: "
                    "their fit scores are within 3 points."
                )
            elif ranked and ranked[0].variant_id != check.variant_id:
                notes.append(
                    f"The {self.names[ranked[0].variant_id]} has a higher fit score. "
                    "The critic chose differently for the reasons above."
                )
        if unresolved:
            notes.append(
                "The critic still had doubts after two revisions, so treat this with care."
            )
        return (
            Decision(
                verdict=check.verdict,
                headline=headline,
                variant_id=check.variant_id,
                reasons=reasons,
                compromise=compromise,
                notes=notes,
            ),
            removed,
        )

    def _columns(
        self, pack: EvidencePack, comparison: ComparisonOutput, decision: Decision
    ) -> list[Column]:
        notes = {x.laptop_id: x for x in comparison.laptops}
        bought = decision.verdict in ("buy", "buy_alternative")
        columns = []
        for c in pack.candidates:
            laptop, offer = c.laptop, c.offer
            rows = {}
            for label, attribute in TABLE_ROWS.items():
                found = laptop.values(attribute)
                shown = dict.fromkeys(show_value(attribute, f.value, f.unit) for f in found)
                text = " or ".join(shown).replace(" in the Blender benchmark", "")
                rows[label] = Cell(
                    text=text or "Not verified", fact_id=found[0].fact_id if found else None
                )
            if offer:
                rows["Operating system"] = Cell(text=os_text(offer.os), fact_id=offer.fact_id)
                rows["Warranty"] = Cell(
                    text=warranty_text(offer.warranty, offer.warranty_months),
                    fact_id=offer.fact_id,
                )
            score = pack.score_of(laptop.variant_id)
            own = notes.get(laptop.variant_id)
            columns.append(
                Column(
                    variant_id=laptop.variant_id,
                    name=self.names[laptop.variant_id],
                    configuration=laptop.configuration,
                    status=c.status,
                    chosen=bought and laptop.variant_id == decision.variant_id,
                    price=Cell(
                        text=f"{offer.price_egp:,} EGP" if offer else "No price",
                        fact_id=offer.fact_id if offer else None,
                    ),
                    price_note=f"{offer.store}, checked {offer.checked}"
                    + ("" if offer.fresh else ", older than 30 days")
                    + ("" if offer.stock == "in_stock" else ", not in stock")
                    if offer
                    else "",
                    url=offer.url if offer else "",
                    budget=budget_text(c),
                    checks=[f"Fails: {r}" for r in c.requirements.failed]
                    + [f"Can't verify: {r}" for r in c.requirements.unknown],
                    rows=rows,
                    score=score.score if score else None,
                    disqualified=bool(c.requirements.failed),
                    strengths=own.strengths if own else [],
                    tradeoffs=own.tradeoffs if own else [],
                )
            )
        order = {s.variant_id: i for i, s in enumerate(pack.scores)}
        return sorted(columns, key=lambda c: (not c.chosen, order[c.variant_id]))

    def _chat_text(self, plan: Plan, decision: Decision, columns: list[Column]) -> str:
        count = f"I compared {len(columns)} laptops. " if len(columns) > 1 else ""
        wish = next((n for n in decision.notes if n.startswith("I can't verify")), "")
        reason = decision.reasons[0].text if decision.reasons else ""
        if not reason and decision.notes and decision.notes[0] != wish:
            reason = decision.notes[0]
        parts = [wish, f"{count}{decision.headline}.", reason]
        return " ".join(p for p in parts if p)

    # Shared helpers

    def _search(self, builder: EvidenceBuilder, terms: list[str], laptops: list[Laptop]) -> None:
        """Look up passages, for each laptop separately so none is crowded out."""
        found: dict[str, Passage] = {}
        products = list(dict.fromkeys(x.product_id for x in laptops))
        terms = [t for t in terms if t.strip()]
        for term in terms:
            for product in products or [None]:
                hits = search_documents(
                    self.db,
                    self.store,
                    term,
                    [product] if product else None,
                    1 if products else 3,
                    self.collection,
                )
                for passage in hits:
                    # A listing for another version of the same model would mislead.
                    if self._is_other_version(passage, laptops):
                        continue
                    found.setdefault(passage.chunk_id, passage)
        safe, flagged = screen_passages(list(found.values()))
        builder.add_passages(safe, flagged)
        details = [f"{p.title}, {p.section}" for p in safe]
        details += [
            f"Excluded, it contains instructions instead of product data: {p.title}"
            for p in flagged
        ]
        title = f"Searched our documents: {len(safe)} passages"
        if flagged:
            title += f", {len(flagged)} excluded as untrusted"
        self._step("Tools", title, [f"Search terms: {', '.join(terms) or 'none'}", *details])

    def _is_other_version(self, passage: Passage, laptops: list[Laptop]) -> bool:
        wanted = {x.variant_id for x in laptops}
        owners = {
            laptop.variant_id
            for laptop in self.laptops
            for source in [f.source_id for f in laptop.facts]
            if source == passage.source_id
        }
        return bool(wanted and owners and not owners & wanted)

    def _check_claims(
        self, claims: list[Claim], pack: EvidencePack, about: str | None = None
    ) -> tuple[list[Claim], list[RemovedClaim]]:
        facts = pack.facts
        if about:
            # Passages belong to a product, so let them support claims about its versions.
            product = pack.candidate(about).laptop.product_id
            owned = {p.chunk_id for p in pack.passages if p.product_id == product}
            facts = {
                i: f.model_copy(update={"variant_id": about}) if i in owned else f
                for i, f in facts.items()
            }
        check = validate_claims(claims, facts, [x.name for x in self.laptops], about)
        for item in check.removed:
            log.info("Removed claim '%s': %s", item.text, item.reason)
        return check.kept, check.removed

    def _log_plan(self, plan: Plan, profile: UserProfile, reply: Reply) -> None:
        details = [f"Request type: {plan.intent.replace('_', ' ')}"]
        if plan.intent != "out_of_scope":
            details += [line.removeprefix("- ") for line in needs_text(profile).split("\n")]
            if not profile.priorities and plan.intent != "fact":
                names = join_words([CRITERION_NAMES[c] for c in DEFAULT_PRIORITIES])
                details.append(f"No priorities given, so scores use {names}")
        self._step("Orchestrator", "Read the request and made a plan", details, reply)

    def _log_claim_check(self, kept: int, removed: list[RemovedClaim]) -> None:
        self._step(
            "Claim check",
            f"Kept {kept} sourced claims and removed {len(removed)}",
            [f"Removed: “{r.text}” Reason: {r.reason}." for r in removed],
        )

    def _step(
        self, agent: str, title: str, details: list[str] | None = None, reply: Reply | None = None
    ) -> None:
        step = Step(
            agent=agent,
            title=title,
            details=details or [],
            model=reply.model if reply else "",
            cached=reply.cached if reply else False,
        )
        self.steps.append(step)
        if self.on_step:
            self.on_step(step)

    def _finish(self, answer: Answer) -> Answer:
        answer.steps = self.steps
        return answer
