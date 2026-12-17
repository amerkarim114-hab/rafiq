/**
 * Streaming client for the OpenAI chat-completions protocol.
 *
 * The endpoint below is a public, keyless one, so the page works with no
 * account and no secret in the bundle. Swap ENDPOINT/MODEL for Groq,
 * OpenRouter or anything else that speaks the same protocol - the rest of
 * the app does not care.
 */

export const ENDPOINT = 'https://rafiq-api.amerkarimahmed114.workers.dev';
export const MODEL = 'rafiq';

const RETRYABLE = new Set([408, 409, 425, 429, 500, 502, 503, 504]);

function body(messages, { temperature = 0.8, maxTokens = 1200, stream = true } = {}) {
  return JSON.stringify({
    model: MODEL,
    messages,
    temperature,
    max_tokens: maxTokens,
    stream
  });
}

/** Yield text deltas as the model writes them. */
export async function* streamChat(messages, options = {}) {
  let lastError = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const response = await fetch(ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body(messages, { ...options, stream: true }),
        signal: options.signal
      });
      if (!response.ok || !response.body) {
        if (RETRYABLE.has(response.status) || response.status === 0) {
          throw new Error(`HTTP ${response.status}`);
        }
        throw Object.assign(new Error(`HTTP ${response.status}`), { fatal: true });
      }
      const sourceUrl = response.headers.get('X-Rafiq-Source-Url');
      if (sourceUrl && typeof options.onSource === 'function') {
        let title = '';
        try { title = decodeURIComponent(response.headers.get('X-Rafiq-Source-Title') || ''); } catch (_) {}
        try {
          options.onSource({ url: decodeURIComponent(sourceUrl), title });
        } catch (_) { /* a missing source must never break the reply */ }
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let produced = false;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';
        for (const raw of lines) {
          const line = raw.trim().replace(/^data:\s*/, '');
          if (!line || line === '[DONE]') continue;
          try {
            const chunk = JSON.parse(line);
            const text = chunk?.choices?.[0]?.delta?.content;
            if (text) { produced = true; yield text; }
          } catch (_) { /* a partial line, ignore */ }
        }
      }
      if (produced) return;
      throw new Error('empty response');
    } catch (error) {
      if (error?.fatal || options.signal?.aborted) throw error;
      lastError = error;
      await new Promise((resolve) => setTimeout(resolve, 700 * (attempt + 1)));
    }
  }
  throw lastError ?? new Error('network');
}

/** One non-streaming call, used for internal summaries. */
export async function complete(messages, options = {}) {
  const response = await fetch(ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body(messages, { temperature: 0.2, maxTokens: 240, stream: false, ...options })
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const data = await response.json();
  return (data?.choices?.[0]?.message?.content ?? '').trim();
}