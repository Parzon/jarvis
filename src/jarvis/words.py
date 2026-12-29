"""The words the fixed phrases know, English and Hindi in Latin letters, and how a sentence becomes words."""

import re

VERBS = {
    **dict.fromkeys(["on", "jala", "jalao", "chalu", "chala", "chalao"], "on"),
    **dict.fromkeys(["off", "band", "bujha", "bujhao", "kill"], "off"),
    **dict.fromkeys(["up", "raise", "increase", "badha", "badhao"], "up"),
    **dict.fromkeys(["down", "lower", "reduce", "decrease", "kam", "ghatao"], "down"),
    **dict.fromkeys(["brighter", "brighten"], "brighter"),
    **dict.fromkeys(["dim", "dimmer", "darker"], "dimmer"),
    **dict.fromkeys(["faster", "tez"], "faster"),
    **dict.fromkeys(["slower", "slow", "dheere"], "slower"),
    **dict.fromkeys(["warmer"], "warmer"),
    **dict.fromkeys(["cooler", "colder"], "cooler"),
    **dict.fromkeys(["full", "max", "maximum"], "max"),
    **dict.fromkeys(["open", "khol", "kholo"], "open"),
    "close": "close",
    "lock": "lock",
    "unlock": "unlock",
}
VAGUE = {
    **dict.fromkeys(["light", "batti"], "light"),
    "lights": "lights",
    **dict.fromkeys(["lamp", "lamps"], "lamp"),
    **dict.fromkeys(["it", "that", "this", "them", "these", "those"], "it"),
    **dict.fromkeys(["all", "every", "sab", "saari", "sari", "saare"], "all"),
    "everything": "everything",
}
UNITS = {
    "percent": "percent",
    "brightness": "brightness",
    "roshni": "brightness",
    "degree": "degree",
    "degrees": "degree",
    "temperature": "temperature",
    "speed": "speed",
}
SMALL = {"bit", "little", "slightly", "thoda", "thodi", "notch"}
SEPARATORS = {",", "and", "aur", "then", "also", "."}
FILLERS = set(
    [
        "the",
        "a",
        "an",
        "please",
        "kindly",
        "can",
        "could",
        "you",
        "will",
        "would",
        "my",
        "me",
        "for",
        "of",
        "in",
        "into",
        "from",
        "jarvis",
        "hey",
        "ok",
        "okay",
        "turn",
        "take",
        "switch",
        "put",
        "set",
        "make",
        "get",
        "keep",
        "give",
        "change",
        "adjust",
        "now",
        "just",
        "ki",
        "ka",
        "ke",
        "ko",
        "mein",
        "karo",
        "kar",
        "karna",
        "kardo",
        "do",
        "dena",
        "de",
        "dijiye",
        "kijiye",
        "krdo",
        "zara",
        "house",
        "home",
        "whole",
        "ghar",
    ]
)
ONES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
HINDI = {"ek": 1, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "das": 10, "bees": 20, "pachaas": 50}
NUMBERS = (
    {word: value for value, word in enumerate(ONES)} | {t: 10 * n for n, t in enumerate(TENS, 2)} | HINDI
)


def plain(text: str) -> list[str]:
    """Lower-case words without punctuation. Commas and full stops between words stay, as separators."""
    text = (
        text.lower().replace("’", "'").replace("a/c", "ac").replace("%", " percent ").replace("°", " degree ")
    )
    text = re.sub(r"\bwhat's\b", "what is", text)
    text = re.sub(r"\bi'm\b", "i am", text)
    text = re.sub(r"\ba(?:\.c\.?| c)(?=\s|$)", "ac", text)
    text = re.sub(r"\bdo degrees?\b", "2 degree", text)  # Hindi "do" is two here, and "give" everywhere else
    text = re.sub(rf"\b({'|'.join(TENS)})[ -]({'|'.join(ONES[1:10])})\b", _joined_number, text)
    text = re.sub(r"(?<=\d)(?=[a-z])", " ", text)
    words = re.findall(r"\d+[.,:]\d+|[^\W_]+(?:'[^\W_]+)?|[^\w\s]", text)
    while words and words[-1] in (".", ",", "!", "?"):
        words.pop()
    greeting = 0
    while greeting < len(words) and words[greeting] in ("hey", "ok", "okay", "jarvis", ","):
        greeting += 1
    return words[greeting:]


def _joined_number(found: re.Match[str]) -> str:
    return str(NUMBERS[found[1]] + NUMBERS[found[2]])
