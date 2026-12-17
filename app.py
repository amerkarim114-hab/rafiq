"""Rafiq — a companion chat that searches, draws, and adapts to whoever is talking.

Runs anywhere Python 3.10+ runs. On a host that gives a PORT, it binds to it.

    python app.py            # local: http://127.0.0.1:7860
    PORT=8080 python app.py  # any PaaS (Railway, Render, Fly, a VPS)
"""

from __future__ import annotations

import inspect
import os
import re

import gradio as gr

from core import i18n, images, web
from core.config import load_settings
from core.llm import ChatClient, ProviderError, RateLimited
from core.memory import Conversation, summary_request
from core.persona import StyleProfile, build_system_prompt
from core.tools import compute_hint

SETTINGS = load_settings()
CLIENT = ChatClient(SETTINGS)
GRADIO_MAJOR = int(gr.__version__.split(".")[0])
THEME = gr.themes.Soft()

IMAGE_HINT = re.compile(
    r"(ارسم|ارسملي|ارسم لى|صمم|صورة|صورلي|رسمة|draw|paint|generate an image|create an image|"
    r"make an image|image of|picture of|illustration of)", re.IGNORECASE)
SEARCH_HINT = re.compile(
    r"(ابحث|بحث|دور على|هاتلي معلومات|اخبار|أخبار|news|search|look up|google|who is|what is|"
    r"when did|where is|how much is|latest|current|من هو|ما هو|متى|أين|ايه هي|إيه هي)", re.IGNORECASE)
WEATHER_HINT = re.compile(r"(الطقس|الجو|درجة الحرارة|weather|forecast|temperature in)", re.IGNORECASE)
URL_RE = re.compile(r"https?://[^\s<>\"')]+")

IMAGE_PROMPT_WRITER = (
    "You turn a request into one image-generation prompt. Reply with the prompt only: "
    "English, comma-separated phrases, 40 words at most, describing subject, setting, "
    "light, colour and style, with strong visual detail. No quotes, no preamble."
)

TOOL_RULES = """Tools you have right now
- You can search and read pages: when results are supplied, they are real and fresh. Use them, and cite the page you used as a markdown link.
- When the person asks for a picture, one is generated from your description and shown next to your message.
- You can read the current date and time, do arithmetic, and report the weather for a named place.
- If you were not given a source and you do not know, say so. Never pretend to have searched, and never invent a link."""


def _chatbot_kwargs() -> dict:
    kwargs = {
        "label": "Conversation",
        "show_label": False,
        "height": 540,
        "elem_id": "chat",
        "bubble_full_width": False,
    }
    params = inspect.signature(gr.Chatbot.__init__).parameters
    if "type" in params:
        kwargs["type"] = "messages"
    for optional in ("bubble_full_width",):
        if optional not in params:
            kwargs.pop(optional, None)
    return kwargs


def detect_intent(message: str) -> str:
    text = message or ""
    if IMAGE_HINT.search(text) and not URL_RE.search(text):
        return "image"
    if WEATHER_HINT.search(text):
        return "weather"
    if URL_RE.search(text):
        return "read"
    if SEARCH_HINT.search(text):
        return "search"
    return "chat"


FILLER = re.compile(
    r"\b(ابحث|ابحثلي|بحث|دور|دورلي|هاتلي|هات|معلومات|عن|على|لي|من|في|هو|هي|ما|ايه|إيه|"
    r"please|pls|search|look|up|for|about|tell|me|who|what|is|the|a|an|of|in|on)\b",
    re.IGNORECASE,
)


def _query_from(message: str) -> str:
    query = URL_RE.sub(" ", message or "")
    query = re.sub(r"[\?؟!،,\.:]+", " ", query)
    query = FILLER.sub(" ", query)
    query = re.sub(r"\s+", " ", query).strip()
    return query[:180] or (message or "")[:180]


def _stream(messages, temperature):
    return CLIENT.stream(messages, temperature=temperature)


def respond(message, history, state, mirror, temperature, lang):
    """One turn: route to a tool when one applies, otherwise just talk."""
    message = (message or "").strip()
    history = list(history or [])
    if lang not in ("ar", "en"):
        lang = "ar" if re.search(r"[\u0600-\u06FF]", message) else "en"
    strings = i18n.strings(lang)
    if not message:
        yield history, state, "", gr.update()
        return

    conversation = Conversation.from_state(state)
    conversation.add_user(message)
    profile = StyleProfile.from_messages(conversation.user_messages()) if mirror else None
    system = build_system_prompt(profile, TOOL_RULES)
    hint = compute_hint(message, SETTINGS.timezone)
    intent = detect_intent(message)

    # ---- pictures -------------------------------------------------------
    if intent == "image":
        yield history + [{"role": "user", "content": message},
                         {"role": "assistant", "content": f"_{strings['drawing']}_"}], state, "", gr.update()
        prompt = CLIENT.complete(
            [{"role": "system", "content": IMAGE_PROMPT_WRITER},
             {"role": "user", "content": message}],
            temperature=0.7, max_tokens=120,
        ) or message
        prompt = prompt.strip().strip('"')[:600]
        path, url = images.generate(f"{prompt}, {images.DETAIL}")
        if path:
            caption = f"{strings['image_done']}\n\n`{prompt}`"
            entry = gr.ChatMessage(role="assistant", content=[gr.Image(path), caption])
        else:
            entry = {"role": "assistant", "content": strings["image_failed"]}
        history = history + [{"role": "user", "content": message}, entry]
        conversation.add_assistant(f"[generated image] {prompt}")
        yield history, conversation.to_state(), "", gr.update()
        return

    # ---- search, page reading, weather ----------------------------------
    evidence = ""
    sources: list[dict] = []
    if intent in ("search", "read", "weather"):
        status = strings["searching"] if intent != "weather" else strings["searching"]
        yield history + [{"role": "user", "content": message},
                         {"role": "assistant", "content": f"_{status}_"}], state, "", gr.update()
        if intent == "weather":
            place = _query_from(message) or "Cairo"
            report = web.weather(place)
            if report:
                evidence = f"### Weather (open-meteo.com, fetched now)\n{report}"
        elif intent == "read":
            url = URL_RE.search(message).group(0)
            page = web.read(url)
            if page:
                evidence = f"### {url}\n{page[:3000]}"
                sources = [{"title": url, "url": url}]
        else:
            query = _query_from(message)
            langs = ("ar", "en") if re.search(r"[\u0600-\u06FF]", message) else ("en", "ar")
            sources, evidence = web.research(query, langs=langs)
        hint = (hint + "\n\n" if hint else "") + evidence

    # ---- talk -----------------------------------------------------------
    history = history + [{"role": "user", "content": message},
                         {"role": "assistant", "content": ""}]
    buffer = ""
    try:
        for delta in _stream(conversation.payload(system, hint), temperature):
            buffer += delta
            if len(buffer) < 40 and buffer.upper().startswith("SEARCH:"):
                break
            history[-1] = {"role": "assistant", "content": buffer}
            yield history, state, "", gr.update()
    except RateLimited:
        history[-1] = {"role": "assistant", "content": strings["busy"]}
        yield history, state, "", gr.update()
        return
    except ProviderError:
        history[-1] = {"role": "assistant", "content": strings["error"]}
        yield history, state, "", gr.update()
        return

    # the model asked to search instead of answering
    if buffer.upper().startswith("SEARCH:") and not evidence:
        query = buffer.split(":", 1)[1].strip()[:180]
        langs = ("ar", "en") if re.search(r"[\u0600-\u06FF]", query) else ("en", "ar")
        sources, evidence = web.research(query, langs=langs)
        if evidence:
            history[-1] = {"role": "assistant", "content": f"_{strings['searching']}_"}
            yield history, state, "", gr.update()
            buffer = ""
            try:
                for delta in _stream(conversation.payload(system, evidence), temperature):
                    buffer += delta
                    history[-1] = {"role": "assistant", "content": buffer}
                    yield history, state, "", gr.update()
            except RateLimited:
                history[-1] = {"role": "assistant", "content": strings["busy"]}
                yield history, state, "", gr.update()
                return
            except ProviderError:
                history[-1] = {"role": "assistant", "content": strings["error"]}
                yield history, state, "", gr.update()
                return

    if sources:
        listing = "\n".join(f"- [{s['title']}]({s['url']})" for s in sources[:3])
        buffer = f"{buffer}\n\n**{strings['sources']}**\n{listing}"
        history[-1] = {"role": "assistant", "content": buffer}
        yield history, state, "", gr.update()

    conversation.add_assistant(buffer)
    if conversation.needs_compression():
        older = conversation.take_for_summary()
        conversation.apply_summary(CLIENT.complete(summary_request(older), temperature=0.2, max_tokens=240))
    yield history, conversation.to_state(), "", gr.update()


def reset(lang):
    return [], Conversation().to_state(), "", gr.update(value="")


def apply_language(lang):
    strings = i18n.strings(lang)
    return (
        gr.update(value=f"## {strings['tagline']}"),
        gr.update(value=strings["intro"]),
        gr.update(placeholder=strings["placeholder"]),
        gr.update(value=strings["send"]),
        gr.update(value=strings["clear"]),
        gr.update(label=strings["mirror"], info=strings["mirror_info"]),
        gr.update(label=strings["temperature"], info=strings["temperature_info"]),
    )


def build_ui() -> gr.Blocks:
    blocks_kwargs = {"title": "Rafiq", "analytics_enabled": False}
    if GRADIO_MAJOR < 6:
        blocks_kwargs["theme"] = THEME
        blocks_kwargs["css"] = CSS
    with gr.Blocks(**blocks_kwargs) as demo:
        state = gr.State(Conversation().to_state())

        with gr.Row():
            with gr.Column(scale=4):
                header = gr.Markdown(f"## {i18n.STRINGS['en']['tagline']}")
                chatbot = gr.Chatbot(**_chatbot_kwargs())
                with gr.Row():
                    message = gr.Textbox(
                        placeholder=i18n.STRINGS["en"]["placeholder"],
                        show_label=False, lines=1, max_lines=6, autofocus=True,
                        container=False, scale=8,
                    )
                    send = gr.Button(i18n.STRINGS["en"]["send"], variant="primary", scale=1)
            with gr.Column(scale=1, min_width=230):
                intro = gr.Markdown(i18n.STRINGS["en"]["intro"])
                language = gr.Dropdown(
                    choices=[label for label, _ in i18n.CHOICES],
                    value=i18n.CHOICES[0][0],
                    label="Language / اللغة",
                )
                mirror = gr.Checkbox(value=True, label=i18n.STRINGS["en"]["mirror"],
                                     info=i18n.STRINGS["en"]["mirror_info"])
                temperature = gr.Slider(0.0, 1.3, value=SETTINGS.temperature, step=0.1,
                                        label=i18n.STRINGS["en"]["temperature"],
                                        info=i18n.STRINGS["en"]["temperature_info"])
                clear = gr.Button(i18n.STRINGS["en"]["clear"])
                gr.Markdown(
                    f'<div style="font-size:.78rem;opacity:.7;line-height:1.5">'
                    f'Engine: {SETTINGS.provider.label} · {SETTINGS.model}<br>'
                    f'Search: Wikipedia · Images: Pollinations · Weather: open-meteo<br>'
                    f'Rafiq is an AI and can be wrong. Nothing is stored.</div>'
                )

        lang_code = gr.State("auto")
        inputs = [message, chatbot, state, mirror, temperature, lang_code]
        outputs = [chatbot, state, message, language]

        language.change(lambda label: dict(i18n.CHOICES).get(label, "auto"), language, lang_code, queue=False)
        language.change(apply_language, lang_code,
                        [header, intro, message, send, clear, mirror, temperature], queue=False)

        send.click(respond, inputs=inputs, outputs=outputs, show_progress="hidden")
        message.submit(respond, inputs=inputs, outputs=outputs, show_progress="hidden")
        clear.click(reset, lang_code, outputs, show_progress="hidden")

    return demo


CSS = """
.gradio-container { max-width: 1080px !important; margin: 0 auto; }
#chat { border-radius: 18px; }
footer { display: none !important; }
"""


def main() -> None:
    ui = build_ui()
    launch_kwargs: dict = {
        "server_name": os.environ.get("GRADIO_SERVER_NAME", "0.0.0.0"),
        "server_port": int(os.environ.get("PORT", os.environ.get("GRADIO_SERVER_PORT", 7860))),
    }
    if GRADIO_MAJOR >= 6:
        launch_kwargs["theme"] = THEME
        launch_kwargs["css"] = CSS
    ui.queue(default_concurrency_limit=8).launch(**launch_kwargs)


if __name__ == "__main__":
    main()
