import re

# One emoji is often several characters joined together. An astronaut is a person,
# a skin tone, an invisible joiner and a rocket, so checking for one character won't do.
SYMBOL = "[\u2190-\u23ff\u2500-\u2775\u2794-\u2bff\U0001f000-\U0001f0ff\U0001f300-\U0001faff]"
SKIN_TONE = "[\U0001f3fb-\U0001f3ff]"
PART = f"{SYMBOL}{SKIN_TONE}?\ufe0f?"
JOINER = "\u200d"

ONE_EMOJI = re.compile(
    "|".join(
        (
            f"{PART}(?:{JOINER}{PART}){{0,3}}",  # Most emojis. A family has 4 parts.
            "[\U0001f1e6-\U0001f1ff]{2}",  # Country flags are 2 special letters.
            # England, Scotland and Wales are a black flag and a hidden name.
            "\U0001f3f4\U000e0067\U000e0062(?:"
            "\U000e0065\U000e006e\U000e0067|\U000e0073\U000e0063\U000e0074|\U000e0077\U000e006c\U000e0073"
            ")\U000e007f",
            "[0-9#*]\ufe0f?\u20e3",  # Number buttons.
            # Letters and signs, which can't be joined, so nobody can spell words with them.
            "[\u00a9\u00ae\u203c\u2049\u2122\u2139\u24c2\u3030\u303d\u3297\u3299"
            "\U0001f170\U0001f171\U0001f17e\U0001f17f\U0001f18e\U0001f191-\U0001f19a"
            "\U0001f201-\U0001f251]\ufe0f?",
        )
    )
)


def is_one_emoji(text: str) -> bool:
    return ONE_EMOJI.fullmatch(text) is not None
