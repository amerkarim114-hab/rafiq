/**
 * Rafiq API - a thin Cloudflare Worker in front of Groq.
 *
 * The Groq key lives here as a secret, never in the page. The browser sends
 * the same OpenAI-style payload the page always sent; the Worker tries the
 * free Groq models in order and streams the first answer straight back.
 */

const MODELS = ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"];
const GROQ = "https://api.groq.com/openai/v1/chat/completions";
const ALLOWED = new Set([
  "https://amerkarim114-rafiq.static.hf.space",
  "https://amerkarim114-rafiq.hf.space"
]);

function cors(origin) {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin"
  };
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors(origin) });
    }
    if (!ALLOWED.has(origin)) {
      return new Response(JSON.stringify({ error: "origin not allowed" }), {
        status: 403,
        headers: { "Content-Type": "application/json" }
      });
    }
    if (request.method !== "POST") {
      return new Response(JSON.stringify({ error: "method not allowed" }), {
        status: 405,
        headers: { ...cors(origin), "Content-Type": "application/json" }
      });
    }

    let body;
    try {
      body = await request.json();
    } catch (e) {
      return new Response(JSON.stringify({ error: "bad json" }), {
        status: 400,
        headers: { ...cors(origin), "Content-Type": "application/json" }
      });
    }

    const messages = body.messages;
    if (!Array.isArray(messages) || !messages.length) {
      return new Response(JSON.stringify({ error: "messages required" }), {
        status: 400,
        headers: { ...cors(origin), "Content-Type": "application/json" }
      });
    }

    const payload = {
      messages,
      temperature: typeof body.temperature === "number" ? body.temperature : 0.8,
      max_tokens: Number.isFinite(body.max_tokens) ? body.max_tokens : 1200,
      stream: body.stream !== false
    };

    let lastError = "no model available";
    let rateLimited = false;

    for (const model of MODELS) {
      let response;
      try {
        response = await fetch(GROQ, {
          method: "POST",
          headers: {
            "Authorization": `Bearer ${env.GROQ_API_KEY}`,
            "Content-Type": "application/json"
          },
          body: JSON.stringify({ model, ...payload })
        });
      } catch (e) {
        lastError = `${model}: network`;
        continue;
      }

      if (response.status === 429) {
        rateLimited = true;
        lastError = `${model}: rate limited`;
        continue;
      }
      if (response.status === 400 || response.status === 404) {
        lastError = `${model}: ${response.status}`;
        continue;
      }
      if (!response.ok) {
        lastError = `${model}: ${response.status}`;
        continue;
      }

      const headers = {
        ...cors(origin),
        "Cache-Control": "no-store",
        "Content-Type": payload.stream
          ? "text/event-stream; charset=utf-8"
          : "application/json; charset=utf-8",
        "X-Rafiq-Model": model
      };
      return new Response(response.body, { status: 200, headers });
    }

    return new Response(
      JSON.stringify({ error: lastError, busy: rateLimited }),
      {
        status: rateLimited ? 429 : 502,
        headers: { ...cors(origin), "Content-Type": "application/json" }
      }
    );
  }
};
