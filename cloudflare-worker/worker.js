/**
 * Rafiq API - a thin Cloudflare Worker in front of Groq, with a Wikipedia
 * lookup so the answer can carry a real source.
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
const UA = "Rafiq/1.0 (+https://amerkarim114-rafiq.static.hf.space)";

// A question worth looking up. Anything else is just conversation.
const LOOKUP = /(\b(search|look up|who|what|when|where|which|how many|how much|why|facts?|news)\b|ابحث|بحث|مين|من هو|من هي|ما هو|ما هي|ايه هو|ايه هي|إيه هو|إيه هي|ايه |إيه |امتى|متى|فين|أين|كام|كم|ليه|ازاي|كيف|هل |اخبار|أخبار|معلومات|تاريخ)/i;
const STOP = new Set([
  "ايه", "إيه", "هو", "هي", "من", "في", "على", "عن", "ما", "هل", "مين", "امتى",
  "متى", "فين", "أين", "ازاي", "كيف", "ليه", "لماذا", "قولي", "قوللى", "جاوبني",
  "بالمصري", "المصدر", "و", "أو", "او", "يا", "النهاردة", "دلوقتي",
  "وجاوبني", "جاوبني", "وقولي", "قولي", "قوللى", "عايز", "أعرف", "اعرف",
  "عشان", "بس", "كده", "من فضلك", "لو سمحت", "يعني", "بقى",
  "اتولد", "اتوفى", "مات", "عاش", "ولد", "اتجوز", "اشتغل", "أسس", "اسس", "عمل",
  "what", "is", "the", "who", "when", "where", "why", "how", "of", "in", "on",
  "tell", "me", "about", "please", "and", "or", "a", "an", "to", "for", "was"
]);

function cors(origin) {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Expose-Headers": "X-Rafiq-Source-Url, X-Rafiq-Source-Title",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin"
  };
}

function searchQuery(text) {
  const cleaned = String(text || "")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[?؟!.,،:;"'()]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const words = cleaned.split(" ").filter((w) => w.length > 1 && !STOP.has(w.toLowerCase()));
  return (words.join(" ") || cleaned).slice(0, 160);
}

/** Real web search through Tavily (free plan, no card). */
async function webSearch(text, env) {
  if (!env.TAVILY_API_KEY) return [];
  const query = searchQuery(text) || String(text || "").slice(0, 160);
  if (!query || query.length < 3) return [];
  try {
    const response = await fetch("https://api.tavily.com/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        api_key: env.TAVILY_API_KEY,
        query,
        max_results: 3,
        search_depth: "basic",
        include_answer: false
      })
    });
    if (!response.ok) return [];
    const data = await response.json();
    return (data.results || [])
      .filter((r) => r && r.url && (r.content || r.title))
      .slice(0, 2)
      .map((r) => ({
        title: String(r.title || r.url).slice(0, 120),
        extract: String(r.content || "").replace(/\s+/g, " ").slice(0, 700),
        url: r.url
      }));
  } catch (e) {
    return [];
  }
}

/** Top Wikipedia hits for a question: title, a short extract and the URL. */
async function wikipedia(text) {
  const query = searchQuery(text);
  if (!query || query.length < 3) return [];
  const lang = /[\u0600-\u06FF]/.test(text) ? "ar" : "en";

  // Long questions make poor search terms, so try the full query and then
  // shorter versions of it until Wikipedia returns something.
  const words = query.split(" ").filter(Boolean);
  const attempts = [query];
  if (words.length > 3) attempts.push(words.slice(0, 3).join(" "));
  if (words.length > 2) attempts.push(words.slice(0, 2).join(" "));

  let pages = [];
  for (const attempt of attempts) {
    const searchUrl =
      `https://api.wikimedia.org/core/v1/wikipedia/${lang}/search/page?q=` +
      `${encodeURIComponent(attempt)}&limit=3`;
    for (let tryNo = 0; tryNo < 2; tryNo += 1) {
      try {
        const response = await fetch(searchUrl, { headers: { "User-Agent": UA } });
        if (!response.ok) {
          // Wikimedia sometimes throttles a burst; one short retry is enough.
          if (tryNo === 0) await new Promise((r) => setTimeout(r, 300));
          continue;
        }
        const data = await response.json();
        pages = (data.pages || []).slice(0, 3);
        break;
      } catch (e) {
        if (tryNo === 0) await new Promise((r) => setTimeout(r, 300));
      }
    }
    if (pages.length) break;
  }
  if (!pages.length) return [];

  // Prefer the article whose title actually carries the question's words.
  const terms = query.split(" ").filter((w) => w.length > 2);
  const score = (page) => {
    const title = String(page.title || "").toLowerCase();
    const desc = String(page.description || "").toLowerCase();
    return terms.reduce((n, term) => {
      const t = term.toLowerCase();
      return n + (title.includes(t) ? 2 : 0) + (desc.includes(t) ? 1 : 0);
    }, 0);
  };
  pages = pages.slice().sort((a, b) => score(b) - score(a));

  // No overlap between the question and the article title means Wikipedia
  // matched on noise. Better to answer without a citation than to cite junk.
  if (!pages.length || score(pages[0]) === 0) return [];

  // One good source beats a list: pass the single most relevant article.
  return pages.slice(0, 1)
    .map((page) => {
      const key = page.key || page.title || "";
      const extract = String(page.excerpt || page.description || "")
        .replace(/<[^>]*>/g, "")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 600);
      if (!key || !extract) return null;
      return {
        title: page.title || key,
        extract,
        url: `https://${lang}.wikipedia.org/wiki/${encodeURIComponent(key.replace(/ /g, "_"))}`
      };
    })
    .filter(Boolean);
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

    let messages = body.messages;
    if (!Array.isArray(messages) || !messages.length) {
      return new Response(JSON.stringify({ error: "messages required" }), {
        status: 400,
        headers: { ...cors(origin), "Content-Type": "application/json" }
      });
    }

    // Look the question up first, then hand the findings to the model.
    const lastUser = [...messages].reverse().find((m) => m && m.role === "user");
    const question = lastUser ? String(lastUser.content || "") : "";
    let sources = [];
    if (LOOKUP.test(question)) {
      sources = await webSearch(question, env);
      if (!sources.length) sources = await wikipedia(question);
    }
    if (sources.length) {
      const notes = sources
        .map((s) => `### ${s.title}\n${s.extract}\nالمصدر: ${s.url}`)
        .join("\n\n");
      messages = [
        {
          role: "system",
          content:
            "عندك تحت نتائج بحث حقيقية من الويب اتجابت دلوقتي. " +
            "استخدمها لو ليها علاقة بسؤال الشخص. " +
            "متكتبش أي رابط ولا سطر 'المصدر:' في ردك — الواجهة بتعرض المصدر كزرار لوحدها. " +
            "لو النتائج مش ليها علاقة بالسؤال، اتجاهلها ومتقولش إنك بحثت.\n\n" +
            notes
        },
        ...messages
      ];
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
        "X-Rafiq-Model": model,
        "X-Rafiq-Sources": String(sources.length),
        ...(sources.length
          ? {
              "X-Rafiq-Source-Url": encodeURIComponent(sources[0].url),
              "X-Rafiq-Source-Title": encodeURIComponent(sources[0].title)
            }
          : {})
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
