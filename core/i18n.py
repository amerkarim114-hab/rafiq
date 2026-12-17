"""Interface strings.

The page follows the visitor: pick Arabic and every label turns Arabic, pick
English and it turns English, leave it on Auto and it stays bilingual. The
replies themselves are always in whatever language the visitor writes in.
"""

from __future__ import annotations

STRINGS = {
    "en": {
        "tagline": "A friend who thinks with you. It picks up how you write and answers in kind.",
        "intro": "**Talk to it like a person.** It answers anything, searches the web when it "
                 "needs facts, draws pictures when you ask, and reads your tone before it "
                 "replies. Nothing you type is saved.",
        "placeholder": "Say anything…",
        "send": "Send",
        "clear": "Start over",
        "mirror": "Match my style",
        "mirror_info": "Reads how you write and replies in kind.",
        "temperature": "Temperature",
        "temperature_info": "Lower is steadier, higher is more playful.",
        "language": "Language",
        "examples_label": "Try one",
        "examples": [
            "ازيك؟ عايز حد يتكلم معايا شوية",
            "اشرحلي الـ transformer كأني عايز أفهمها بجد مش حفظ",
            "I have two job offers and I keep flip-flopping. Help me think.",
            "ارسملي مدينة مستقبلية على البحر بالليل بتفاصيل عالية",
        ],
        "searching": "searching…",
        "drawing": "drawing…",
        "image_done": "Here it is. Tell me what to change and I will redraw it.",
        "image_failed": "The image service did not answer. Try again in a moment.",
        "busy": "The free model service is catching its breath. Give it a few seconds and send that again.",
        "sources": "Sources",
        "error": "I lost the line for a second there. Say that again and I will pick it straight back up.",
    },
    "ar": {
        "tagline": "صاحب بيفكر معاك. بياخد باله من طريقتك في الكلام ويرد بنفس الروح.",
        "intro": "**اتكلم معاه زي أي صاحب.** بيرد على أي حاجة، وبيبحث على النت لما يحتاج معلومة، "
                 "وبيرسم لما تطلب، وبيقرا نبرتك قبل ما يرد. مفيش حاجة بتتسجل.",
        "placeholder": "اكتب أي حاجة…",
        "send": "ابعت",
        "clear": "من الأول",
        "mirror": "قلّد أسلوبي",
        "mirror_info": "بيقرا طريقة كتابتك ويرد زيها.",
        "temperature": "الإبداع",
        "temperature_info": "أقل = أهدى وأدق، أعلى = أجرأ وألعب.",
        "language": "اللغة",
        "examples_label": "جرّب واحدة",
        "examples": [
            "ازيك؟ عايز حد يتكلم معايا شوية",
            "اشرحلي الـ transformer كأني عايز أفهمها بجد مش حفظ",
            "I have two job offers and I keep flip-flopping. Help me think.",
            "ارسملي مدينة مستقبلية على البحر بالليل بتفاصيل عالية",
        ],
        "searching": "بيدور…",
        "drawing": "بيرسم…",
        "image_done": "اتفضل. قولي تعدل إيه وأنا أعيدها.",
        "image_failed": "خدمة الصور ماردتش. جرّب تاني بعد لحظة.",
        "busy": "الخدمة المجانية مزحومة شوية. استنى كام ثانية وابعت تاني.",
        "sources": "المصادر",
        "error": "الخط اتقطع لحظة. قولها تاني وأنا أكمل.",
    },
}

CHOICES = [("Auto / تلقائي", "auto"), ("العربية", "ar"), ("English", "en")]


def strings(lang: str) -> dict:
    return STRINGS.get(lang if lang in STRINGS else "en", STRINGS["en"])
