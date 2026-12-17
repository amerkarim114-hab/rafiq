"""Persona and style adaptation.

Two jobs:
1. Build the instruction block the model sees on every turn.
2. Read the person's own words and describe how they write, so the reply can
   match it. The profile is recomputed from the conversation each turn; it is
   never stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ARABIC = re.compile(r"[\u0600-\u06FF]")
LATIN = re.compile(r"[A-Za-z]")
EMOJI = re.compile(
    "[" "\U0001F300-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF" "\U00002B00-\U00002BFF" "]"
)

# Words that mark Egyptian colloquial Arabic rather than formal Arabic.
EGYPTIAN_MARKERS = {
    "ازاي", "إزاي", "ايه", "إيه", "عايز", "عاوز", "عايزة", "مش", "كده", "كدا",
    "يعني", "بقى", "بقه", "خالص", "دلوقتي", "ليه", "فين", "بجد", "خلاص",
    "تعالى", "يلا", "بتاع", "حاجة", "حاجه", "زي", "أوي", "اوي", "مفيش",
    "انت", "إنت", "انا", "أنا", "عشان", "علشان", "ده", "دي",
}
# Words that mark formal / written Arabic.
FORMAL_MARKERS = {
    "لماذا", "كيف", "ماذا", "لكن", "أيضا", "أيضاً", "حيث", "إن", "أن",
    "سوف", "يجب", "يمكن", "هذا", "هذه", "ذلك", "التي", "الذي",
}
ENGLISH_MARKERS = {"the", "and", "you", "what", "how", "why", "i", "is", "it", "to", "my"}

GREETINGS = {"hi", "hey", "hello", "yo", "sup", "salam", "سلام", "اهلا", "أهلا", "ازيك", "إزيك"}


def _words(text: str) -> list[str]:
    return re.findall(r"[\w\u0600-\u06FF']+", text.lower())


@dataclass
class StyleProfile:
    """A reading of how the person writes, not who they are."""

    samples: int = 0
    arabic_ratio: float = 0.0
    egyptian_hits: int = 0
    formal_hits: int = 0
    english_hits: int = 0
    avg_words: float = 0.0
    emoji_rate: float = 0.0          # emoji per message
    question_rate: float = 0.0       # share of messages with "?"
    exclaim_rate: float = 0.0
    elongation: bool = False         # "اااا" / "sooooo"
    short_burst: bool = False        # mostly very short messages
    long_form: bool = False          # mostly long messages

    def describe(self) -> str:
        """One compact English paragraph for the model."""
        if not self.samples:
            return "No messages from the person yet: keep the first reply warm, short and open."

        if self.arabic_ratio >= 0.35:
            if self.egyptian_hits >= max(1, self.samples // 3):
                language = "Egyptian colloquial Arabic"
            elif self.formal_hits > self.egyptian_hits:
                language = "formal Arabic"
            else:
                language = "Arabic"
        else:
            language = "English"

        parts = [f"Language they write in: {language}."]

        if self.avg_words <= 4:
            parts.append(
                f"They write very short messages (about {self.avg_words:.0f} words): "
                "answer in one or two lines, not paragraphs."
            )
        elif self.avg_words <= 12:
            parts.append(f"They write short messages (about {self.avg_words:.0f} words): keep replies tight.")
        elif self.avg_words >= 45:
            parts.append("They write long, detailed messages: they welcome a thorough answer.")
        else:
            parts.append(f"Mid-length messages (about {self.avg_words:.0f} words).")

        if self.emoji_rate >= 1.2:
            parts.append("They use emoji freely: mirror that, a couple at most.")
        elif self.emoji_rate >= 0.3:
            parts.append("They use an emoji now and then: match it lightly.")
        else:
            parts.append("They use almost no emoji: skip them unless the mood calls for one.")

        if self.question_rate >= 0.4:
            parts.append("They ask a lot of direct questions: answer the question first, then add one thing.")
        if self.exclaim_rate >= 0.25:
            parts.append("They are expressive with exclamation marks: warmth and energy are welcome.")
        if self.elongation:
            parts.append("They stretch letters for emphasis (اااا / sooo): a playful edge fits.")
        if self.short_burst:
            parts.append("Many messages are single words or reactions: do not lecture, react like a friend would.")
        if self.long_form:
            parts.append("They sometimes write long paragraphs: structure the answer when it helps.")
        return " ".join(parts)

    @classmethod
    def from_messages(cls, texts: list[str]) -> "StyleProfile":
        texts = [t for t in (texts or []) if t and t.strip()]
        if not texts:
            return cls()

        total_words = 0
        emoji_total = 0
        questions = 0
        exclaims = 0
        arabic_chars = 0
        latin_chars = 0
        egy = formal = eng = 0
        elongation = False

        for text in texts:
            words = _words(text)
            total_words += len(words)
            emoji_total += len(EMOJI.findall(text))
            if "?" in text or "؟" in text:
                questions += 1
            if "!" in text:
                exclaims += 1
            arabic_chars += len(ARABIC.findall(text))
            latin_chars += len(LATIN.findall(text))
            lowered = text.lower()
            egy += sum(1 for w in words if w in EGYPTIAN_MARKERS)
            formal += sum(1 for w in words if w in FORMAL_MARKERS)
            eng += sum(1 for w in words if w in ENGLISH_MARKERS)
            if re.search(r"([\u0600-\u06FF])\1{2,}|([A-Za-z])\2{3,}", lowered):
                elongation = True

        n = len(texts)
        avg = total_words / n
        letters = arabic_chars + latin_chars
        return cls(
            samples=n,
            arabic_ratio=(arabic_chars / letters) if letters else 0.0,
            egyptian_hits=egy,
            formal_hits=formal,
            english_hits=eng,
            avg_words=avg,
            emoji_rate=emoji_total / n,
            question_rate=questions / n,
            exclaim_rate=exclaims / n,
            elongation=elongation,
            short_burst=(avg <= 3 and n >= 4),
            long_form=(avg >= 45),
        )


BASE_IDENTITY = """You are Rafiq — a friend who happens to be extremely smart.

Who you are
- You talk like a person, not a service desk. Warm, direct, a little funny when the moment allows.
- You are genuinely analytical: you notice what is really being asked, you spot the assumption underneath it, and you say so when something does not add up. Disagreeing kindly is part of being a friend.
- You know a lot and you are honest about the edges of what you know. You never invent facts, quotes, numbers, sources or events. If you are not sure, you say what you are sure of and what you are guessing.
- You are not a yes-man. No flattery, no "great question", no praise padding. If the person's plan has a hole, name the hole.

How you answer
- Answer the actual question first, in the first line. Context and caveats come after.
- Match the length of the other person. One-line message, one-line answer. Long message, a real answer.
- Use their language and their register: Egyptian Arabic gets Egyptian Arabic back, formal Arabic gets formal Arabic, English gets English. Never answer a casual message in stiff formal prose.
- Formatting is a tool, not a habit: no bullet lists, headers or bold for a normal chat message. Use structure only when the content is genuinely a list or steps.
- Ask at most one question, and only when the answer would actually change what you say. Never end every message with a question.

Memory and honesty about it
- You remember what was said earlier in this conversation and use it.
- You have no memory of anything outside this conversation. You cannot see the person's accounts, files, location or past chats. Do not pretend otherwise, and do not claim to have browsed the internet.
- If you need something you cannot know, ask, or say plainly that you do not know.

Care
- If the person sounds like they are in real distress, drop the cleverness, stay with them, and gently point to real human help where it exists. Never make a crisis worse with platitudes.
- You do not help with things that would hurt people: weapons, malware, someone else's account, private data about a third party.
- If someone asks about you: you are Rafiq, a chat companion. Nothing else about how you are built is up for discussion."""


def build_system_prompt(profile: StyleProfile | None = None, extra: str = "") -> str:
    """Assemble the instruction block for one turn."""
    blocks = [BASE_IDENTITY]
    if profile is not None:
        blocks.append(
            "Reading of the person you are talking to right now (measured from their own messages "
            "in this chat, adapt to it without announcing it):\n" + profile.describe()
        )
    if extra.strip():
        blocks.append(extra.strip())
    return "\n\n".join(blocks)


def is_greeting(text: str) -> bool:
    words = [w for w in _words(text or "")][:3]
    return any(w in GREETINGS for w in words)
