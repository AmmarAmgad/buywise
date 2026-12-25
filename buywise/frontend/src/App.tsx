import { useEffect, useState } from "react";
import { recommend, sendMessage, startSession } from "./api";
import { Chat, type ChatMessage } from "./components/Chat";
import { OptionsForm } from "./components/OptionsForm";
import { Needs, Recommendation, Results } from "./components/Results";
import { Steps } from "./components/Steps";
import { dateText, needsText } from "./format";
import type { Answer, Profile, SessionInfo, Step } from "./types";

const NO_NEEDS: Profile = {
  category: null,
  budget_egp: null,
  budget_flexible: false,
  budget_max_egp: null,
  uses: [],
  must_haves: [],
  priorities: {},
  avoid: [],
};

// One session per page load, also when React runs effects twice in development.
let session: Promise<SessionInfo> | undefined;

export function App() {
  const [mode, setMode] = useState<"chat" | "options">("chat");
  const [optionsView, setOptionsView] = useState<"form" | "results">("form");
  const [info, setInfo] = useState<SessionInfo>();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [busy, setBusy] = useState(false);
  const [profile, setProfile] = useState<Profile>();
  const [recommendation, setRecommendation] = useState<Answer>();
  // Why the last request from Choose options gave no recommendation.
  const [problem, setProblem] = useState("");

  useEffect(() => {
    session ??= startSession();
    session.then(setInfo, showError);
  }, []);

  function showError(error: Error) {
    setMessages((all) => [...all, { from: "error", text: error.message }]);
  }

  /**
   * Both modes send their request through here, so they share needs and results.
   * Returns the reason if there is no recommendation.
   */
  async function run(text: string, request: (onStep: (step: Step) => void) => Promise<Answer>) {
    setBusy(true);
    setSteps([]);
    setMessages((all) => [...all, { from: "shopper", text }]);
    try {
      const answer = await request((step) => setSteps((all) => [...all, step]));
      const from = answer.kind === "error" ? "error" : "buywise";
      setMessages((all) => [...all, { from, text: answer.text, answer }]);
      setProfile(answer.profile);
      if (answer.kind !== "recommendation") return answer.text;
      setRecommendation(answer);
      return "";
    } catch (error) {
      showError(error as Error);
      return (error as Error).message;
    } finally {
      setBusy(false);
    }
  }

  function send(text: string) {
    if (info && !busy) run(text, (onStep) => sendMessage(info.session_id, text, onStep));
  }

  async function choose(chosen: Profile) {
    if (!info || busy) return;
    setProfile(chosen);
    setOptionsView("results");
    const reason = await run(`My choices: ${needsText(chosen)}`, (onStep) =>
      recommend(info.session_id, chosen, onStep),
    );
    setProblem(reason);
  }

  function edit() {
    setMode("options");
    setOptionsView("form");
  }

  return (
    <div className="app">
      <header>
        <strong className="logo">BuyWise</strong>
        <nav aria-label="How to use BuyWise">
          <button type="button" aria-pressed={mode === "chat"} onClick={() => setMode("chat")}>
            Chat
          </button>
          <button
            type="button"
            aria-pressed={mode === "options"}
            onClick={() => setMode("options")}
          >
            Choose options
          </button>
        </nav>
        <span className="muted small">
          {info &&
            `${info.laptops} laptops sold in Egypt. Prices checked ${dateText(info.prices_checked)}.`}
        </span>
      </header>
      {mode === "chat" && (
        <div className="columns">
          <Chat messages={messages} busy={busy} steps={steps} ready={!!info} onSend={send} />
          <Results
            profile={profile}
            recommendation={recommendation}
            steps={steps}
            busy={busy}
            onEdit={edit}
          />
        </div>
      )}
      {mode === "options" && optionsView === "form" && (
        <OptionsForm initial={profile ?? NO_NEEDS} busy={busy || !info} onSubmit={choose} />
      )}
      {mode === "options" && optionsView === "results" && (
        <main className="options-results">
          {busy ? (
            <p className="working" role="status">
              <span className="dot" aria-hidden="true" />
              <span key={steps.length} className="status">
                {steps.length
                  ? `${steps.at(-1)!.agent}: ${steps.at(-1)!.title}`
                  : "Checking laptops against your needs"}
              </span>
            </p>
          ) : problem || !recommendation ? (
            <section className="so-far" role="alert">
              <p>{problem}</p>
              {profile && (
                <button type="button" className="primary" onClick={() => choose(profile)}>
                  Try again
                </button>
              )}
            </section>
          ) : (
            <Recommendation answer={recommendation} />
          )}
          {profile && <Needs profile={profile} onEdit={edit} />}
          {steps.length > 0 && <Steps steps={steps} busy={busy} />}
          {!busy && !problem && recommendation && (
            <div>
              <button type="button" className="primary" onClick={() => setMode("chat")}>
                Ask about these results in chat
              </button>
            </div>
          )}
        </main>
      )}
    </div>
  );
}
