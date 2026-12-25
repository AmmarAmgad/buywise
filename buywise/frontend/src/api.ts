import type { Answer, Profile, SessionInfo, Step } from "./types";

const OFFLINE = "BuyWise is not running. Start it again, then reload this page.";

async function request(url: string, body?: unknown, method = "POST"): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body ?? {}),
    });
  } catch {
    throw new Error(OFFLINE);
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    const detail = problem?.detail;
    throw new Error(typeof detail === "string" ? detail : "The request was not accepted.");
  }
  return response;
}

export async function startSession(): Promise<SessionInfo> {
  return (await request("/api/sessions")).json();
}

/** Send a message. `onStep` runs as each agent finishes. */
export async function sendMessage(
  sessionId: string,
  text: string,
  onStep: (step: Step) => void,
): Promise<Answer> {
  return readAnswer(await request(`/api/sessions/${sessionId}/messages`, { text }), onStep);
}

/** Save the chosen needs, then ask for a recommendation. */
export async function recommend(
  sessionId: string,
  profile: Profile,
  onStep: (step: Step) => void,
): Promise<Answer> {
  await request(`/api/sessions/${sessionId}/profile`, profile, "PUT");
  return readAnswer(await request(`/api/sessions/${sessionId}/recommendation`), onStep);
}

/** Read the reply: one JSON object per line, steps first and the answer last. */
async function readAnswer(response: Response, onStep: (step: Step) => void): Promise<Answer> {
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (waiting + value).split("\n");
      waiting = lines.pop() ?? "";
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.type === "answer") return event.answer;
        onStep(event.step);
      }
    }
  } catch {
    throw new Error(OFFLINE);
  }
  throw new Error("The answer was cut off. Please try again.");
}
