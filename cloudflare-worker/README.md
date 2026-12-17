# Rafiq API on Cloudflare Workers

A thin proxy in front of Groq. The key lives in the Worker as a secret
(`wrangler secret put GROQ_API_KEY`), never in the page.

- Tries `qwen/qwen3.8-27b`, then `openai/gpt-oss-120b`, then `openai/gpt-oss-20b`.
- Streams the answer straight through, SSE, same shape as an OpenAI endpoint.
- CORS is limited to the Rafiq static page origin; anything else gets 403.

Deploy: `npx wrangler deploy` from this folder.
