import { useEffect, useState } from "react";
import { sendMessage, startSession } from "./api";
import { Chat, type ChatMessage } from "./components/Chat";
import { Results } from "./components/Results";
import { dateText } from "./format";
import type { Answer, SessionInfo, Step } from "./types";

// One session per page load, also when React runs effects twice in development.
let session: Promise<SessionInfo> | undefined;

export function App() {
  const [info, setInfo] = useState<SessionInfo>();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [busy, setBusy] = useState(false);
  const [latest, setLatest] = useState<Answer>();
  const [recommendation, setRecommendation] = useState<Answer>();

  useEffect(() => {
    session ??= startSession();
    session.then(setInfo, showError);
  }, []);

  function showError(error: Error) {
    setMessages((all) => [...all, { from: "error", text: error.message }]);
  }

  async function send(text: string) {
    if (!info || busy) return;
    setBusy(true);
    setSteps([]);
    setMessages((all) => [...all, { from: "shopper", text }]);
    try {
      const answer = await sendMessage(info.session_id, text, (step) =>
        setSteps((all) => [...all, step]),
      );
      setMessages((all) => [
        ...all,
        { from: answer.kind === "error" ? "error" : "buywise", text: answer.text, answer },
      ]);
      setLatest(answer);
      if (answer.kind === "recommendation") setRecommendation(answer);
    } catch (error) {
      showError(error as Error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app">
      <header>
        <strong className="logo">BuyWise</strong>
        {info && (
          <span className="muted small">
            {info.laptops} laptops sold in Egypt. Prices checked {dateText(info.prices_checked)}.
          </span>
        )}
      </header>
      <div className="columns">
        <Chat messages={messages} busy={busy} steps={steps} ready={!!info} onSend={send} />
        <Results
          profile={latest?.profile}
          recommendation={recommendation}
          steps={busy ? steps : (latest?.steps ?? [])}
          busy={busy}
        />
      </div>
    </div>
  );
}
