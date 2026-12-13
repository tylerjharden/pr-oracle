export const SAVANT_URL = "https://api.subq.ai/v1/chat/completions";
export const SAVANT_MODEL = "subq-savant-1.4";
export const SAVANT_TEMPERATURE = 1;
export const SAVANT_EFFORT = "high";

export type ChatMessage = {
  role: "system" | "user";
  content: string;
};

export function buildSavantBody(messages: ChatMessage[], maxTokens = 16000) {
  if (messages.length === 0) {
    throw new Error("messages are required");
  }
  return {
    model: SAVANT_MODEL,
    temperature: SAVANT_TEMPERATURE,
    reasoning_effort: SAVANT_EFFORT,
    max_tokens: maxTokens,
    messages,
  };
}

export function readApiKey(header: string | null): string {
  if (!header?.startsWith("Bearer ")) {
    throw new Error("missing API key");
  }
  const key = header.slice("Bearer ".length);
  if (!key || key !== key.trim() || key.includes("\n") || key.includes("\r")) {
    throw new Error("invalid API key");
  }
  return key;
}

export function redactKey(text: string, key: string): string {
  if (!key) {
    return text;
  }
  return text.split(key).join("[redacted]");
}

export function parsePredictionJson(text: string): Record<string, unknown> {
  const trimmed = text.trim();
  const start = trimmed.indexOf("{");
  const end = trimmed.lastIndexOf("}");
  const slice = start >= 0 && end > start ? trimmed.slice(start, end + 1) : trimmed;
  const payload: unknown = JSON.parse(slice);
  if (payload === null || typeof payload !== "object" || Array.isArray(payload)) {
    throw new Error("completion JSON must be an object");
  }
  return payload as Record<string, unknown>;
}
