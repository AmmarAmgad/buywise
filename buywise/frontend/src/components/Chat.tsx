import { type FormEvent, useEffect, useRef, useState } from "react";
import type { Answer, Step } from "../types";
import { SourceLinks } from "./SourceLinks";

export interface ChatMessage {
  from: "shopper" | "buywise" | "error";
  text: string;
  answer?: Answer;
}

const EXAMPLES = [
  "I need a laptop for programming and light video editing. My budget is 40,000 EGP but it's a bit flexible. It must have at least 16 GB of memory. I care most about speed, light weight and price.",
  "Should I buy the ASUS Zenbook 14 for university? My budget is 70,000 EGP and light weight matters most.",
  "How many hours does the battery of the HP 15-fd1052ne last?",
];

interface Props {
  messages: ChatMessage[];
  busy: boolean;
  steps: Step[];
  ready: boolean;
  onSend: (text: string) => void;
}

export function Chat({ messages, busy, steps, ready, onSend }: Props) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);

  const opened = useRef(false);

  useEffect(() => {
    // Jump to the end when the chat opens, then glide to new messages (see styles.css).
    end.current?.scrollIntoView({ block: "nearest", behavior: opened.current ? "auto" : "instant" });
    opened.current = true;
  }, [messages, busy, steps]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim() || busy || !ready) return;
    onSend(text.trim());
    setText("");
  }

  return (
    <section className="chat" aria-label="Chat">
      <div className="messages" role="log" aria-live="polite" tabIndex={0} aria-label="Messages">
        {messages.length === 0 && (
          <div className="welcome">
            <p>
              Tell me your budget, what you will use the laptop for, and anything it must have. You
              can also ask about one laptop or compare a few.
            </p>
            <p className="muted small">Try one of these:</p>
            {EXAMPLES.map((example) => (
              <button
                key={example}
                type="button"
                className="example"
                disabled={!ready || busy}
                onClick={() => onSend(example)}
              >
                {example}
              </button>
            ))}
          </div>
        )}
        {messages.map((message, i) => (
          <div key={i} className={`bubble ${message.from}`}>
            {message.text}
            {message.answer?.kind === "fact" && (
              <SourceLinks
                factIds={message.answer.claims.flatMap((c) => c.fact_ids)}
                sources={message.answer.sources}
              />
            )}
            {message.answer?.kind === "fact" &&
              message.answer.conflicts.map((c) => (
                <p key={c} className="small">
                  {c}
                </p>
              ))}
          </div>
        ))}
        {busy && (
          <div className="bubble buywise working">
            <span className="dot" aria-hidden="true" />
            <span key={steps.length} className="status">
              {steps.length
                ? `${steps.at(-1)!.agent}: ${steps.at(-1)!.title}`
                : "Reading your request"}
            </span>
          </div>
        )}
        <div ref={end} />
      </div>
      <form onSubmit={submit}>
        <label htmlFor="message">Your message</label>
        <div className="composer">
          <textarea
            id="message"
            rows={2}
            maxLength={1000}
            value={text}
            placeholder={messages.length ? "Ask a follow-up" : "What are you looking for?"}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
            }}
          />
          <button type="submit" className="primary" disabled={!ready || busy || !text.trim()}>
            Send
          </button>
        </div>
      </form>
    </section>
  );
}
