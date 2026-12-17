# Deploying Rafiq

The app is a single Python process. Anything that runs Python 3.10+ can host it.

## 1. Hugging Face Spaces (what is running now)

1. Create a Space at https://huggingface.co/new-space with **SDK: Gradio** and a blank template.
2. Push this folder to it:

```bash
git init
git remote add origin https://huggingface.co/spaces/<user>/<space>
git add .
git commit -m "Rafiq"
git push
```

The Space builds itself from `README.md` (the frontmatter names `app.py`) and `requirements.txt`.
Free CPU hardware is enough: the model runs elsewhere, the Space only relays text.

To use a paid/keyed engine, add a repository secret in the Space settings
(Settings → Variables and secrets), for example `GROQ_API_KEY`, then restart the Space.

## 2. Railway

```bash
npm i -g @railway/cli
railway login
railway init
railway up
```

Railway detects Python, installs `requirements.txt` and runs `python app.py`.
Add `PORT` handling if you put a proxy in front: the app already reads the
`PORT`/`GRADIO_SERVER_PORT` environment variables Gradio supports.
Free trial credit covers a small always-on service for a while, then it is a few dollars a month.

## 3. PythonAnywhere

1. Upload the folder, or `git clone` it in a Bash console.
2. `mkvirtualenv rafiq --python3.10 && pip install -r requirements.txt`
3. Add a **Web app → Manual configuration → Flask/Django? no: use "Other"** entry and point the WSGI file at `app.py`'s `build_ui()` result, or simpler: run it as an always-on task:
   `python3 /home/<user>/rafiq/app.py`

Note: PythonAnywhere's free tier blocks outbound calls to many external APIs, so the
keyless provider will not work there. A paid plan or a keyed provider is needed.

## 4. Cloudflare Pages / Netlify (static hosts)

These cannot run Python. They work only if you split the app: a static front end
that calls an API you host elsewhere. Not needed for this project.

## Environment variables

| Variable | Meaning | Default |
|---|---|---|
| `RAFIQ_PROVIDER` | force a provider (`groq`, `openrouter`, `huggingface`, `openai`, `pollinations`) | auto |
| `RAFIQ_MODEL` | override the model name | provider default |
| `RAFIQ_TEMPERATURE` | 0.0–1.3 | 0.8 |
| `RAFIQ_MAX_TOKENS` | reply cap | 1200 |
| `RAFIQ_TIMEOUT` | request timeout, seconds | 90 |
| `RAFIQ_TIMEZONE` | clock used for "today"/"now" answers | Africa/Cairo |


## The key that keeps it fast

Pollinations answers with no key at all, but the anonymous free tier allows one
reply and one image every 45 seconds per IP, which makes a shared host feel
broken. A free key from https://enter.pollinations.ai lifts that limit.

Set it in the host's environment:

    POLLINATIONS_API_KEY=sk_...

Nothing else changes: the app sends it as a bearer token when it is present and
falls back to keyless calls when it is not.
