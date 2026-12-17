<!-- ak-author -->
<p align="center">
  <a href="https://eng-amer-karim.vercel.app"><img src="author.png" width="88" height="88" alt="Eng. Amer Karim"></a><br>
  <a href="https://eng-amer-karim.vercel.app"><b>Eng. Amer Karim</b> — Senior 2027 · One Day or Day One</a>
</p>

---

---
title: Rafiq
emoji: 🫂
colorFrom: indigo
colorTo: purple
sdk: gradio
app_file: app.py
pinned: false
license: mit
short_description: A companion chat that adapts to how you talk
---

# Rafiq 🫂

A companion chat app. It answers anything, thinks out loud when the question deserves it, and adapts to how the person in front of it actually writes: language, dialect, length, tone, emoji.

No account needed, no personal data stored, nothing kept between visits.

## What it does

- **Adapts to the speaker.** Before every reply it measures the user's own messages (language, dialect markers, average length, emoji rate, punctuation habits) and folds that into the instructions the model gets.
- **Remembers the conversation.** Short-term window plus a rolling summary of older turns, so long chats stay coherent.
- **Thinks before answering.** The persona asks for one good question instead of a wall of advice, and pushes back when something does not add up.
- **Answers anything.** Open-ended conversation, explanations, planning, code, writing, maths (with a built-in calculator), dates and time.
- **Streams.** Replies appear as they are written.

## Run it locally

```bash
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:7860

## Choose the engine

The app speaks the OpenAI chat-completions protocol, so any provider works. It picks the first one it finds configured:

| Priority | Provider | Env var | Default model |
|---|---|---|---|
| 1 | Groq | `GROQ_API_KEY` | `llama-3.3-70b-versatile` |
| 2 | OpenRouter | `OPENROUTER_API_KEY` | `meta-llama/llama-3.3-70b-instruct` |
| 3 | Hugging Face | `HF_TOKEN` | `Qwen/Qwen2.5-7B-Instruct` |
| 4 | OpenAI | `OPENAI_API_KEY` | `gpt-4o-mini` |
| 5 | Pollinations (keyless) | none | `openai-fast` |

Copy `.env.example` to `.env`, or set the variables on the host. The keyless provider is last so the app runs with zero setup.

## Files

```
app.py            UI and chat loop
core/config.py    provider + settings resolution
core/llm.py       streaming client, retries, fallback
core/persona.py   system prompt and style profiling
core/memory.py    conversation window and rolling summary
core/tools.py     calculator, clock, small helpers
docs/DEPLOY.md    Railway / PythonAnywhere / Cloudflare notes
tests/            offline tests, no network needed
```

## Privacy

Nothing is written to disk. The conversation lives in the browser session's memory and disappears when the tab closes. No analytics, no cookies beyond the session, no personal data in the code, the page or the metadata.

## License

MIT.
