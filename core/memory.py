"""Conversation state: a short window plus a rolling summary.

Nothing is written to disk. The state lives in the Gradio session and dies
with the tab.
"""

from __future__ import annotations

from dataclasses import dataclass, field

WINDOW = 16          # messages kept verbatim
COMPRESS_AT = 22     # compress once the log grows past this
KEEP_RECENT = 8      # messages kept verbatim after a compression

SUMMARY_INSTRUCTION = (
    "Summarise the conversation below for your own later use. Keep names, decisions, "
    "open questions, the person's mood and any preference they stated. Be dense and "
    "factual, no commentary, at most 150 words. Write it in the language most of the "
    "conversation used."
)


@dataclass
class Conversation:
    messages: list[dict] = field(default_factory=list)   # [{"role","content"}]
    summary: str = ""

    def add_user(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def add_assistant(self, text: str) -> None:
        self.messages.append({"role": "assistant", "content": text})

    def reset(self) -> None:
        self.messages.clear()
        self.summary = ""

    def user_messages(self) -> list[str]:
        return [m["content"] for m in self.messages if m["role"] == "user"]

    def turns(self) -> int:
        return sum(1 for m in self.messages if m["role"] == "user")

    def payload(self, system: str, hint: str = "") -> list[dict]:
        """The exact message list sent to the model."""
        head: list[dict] = [{"role": "system", "content": system}]
        if self.summary:
            head.append({
                "role": "system",
                "content": "Summary of the earlier part of this conversation:\n" + self.summary,
            })
        if hint:
            head.append({"role": "system", "content": hint})
        return head + self.messages[-WINDOW:]

    def needs_compression(self) -> bool:
        return len(self.messages) > COMPRESS_AT

    def take_for_summary(self) -> list[dict]:
        cut = len(self.messages) - KEEP_RECENT
        return self.messages[:cut]

    def apply_summary(self, summary: str) -> None:
        if not summary:
            return
        self.summary = (self.summary + "\n" + summary).strip() if self.summary else summary
        self.messages = self.messages[-KEEP_RECENT:]

    def to_state(self) -> dict:
        return {"messages": list(self.messages), "summary": self.summary}

    @classmethod
    def from_state(cls, state: dict | None) -> "Conversation":
        state = state or {}
        return cls(
            messages=[dict(m) for m in state.get("messages", [])],
            summary=state.get("summary", "") or "",
        )


def summary_request(older: list[dict]) -> list[dict]:
    transcript = "\n".join(
        f"{'Person' if m['role'] == 'user' else 'Rafiq'}: {m['content']}" for m in older
    )
    return [
        {"role": "system", "content": SUMMARY_INSTRUCTION},
        {"role": "user", "content": transcript[:12000]},
    ]
