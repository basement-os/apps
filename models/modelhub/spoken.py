# SPDX-License-Identifier: Apache-2.0
"""Write numbers, times and units as words. Language models that speak misread digits and symbols.

Based on the app "HA TTS" of https://github.com/mKenfenheuer/homeassistant-llm by the same author.
"""

import re

DE_ONES = (
    "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn "
    "achtzehn neunzehn"
).split()
DE_TENS = ["", "", *"zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig".split()]
EN_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen"
).split()
EN_TENS = ["", "", *"twenty thirty forty fifty sixty seventy eighty ninety".split()]
MONTHS = "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
UNITS = {
    "de": {
        "°C": "Grad", "°F": "Grad Fahrenheit", "°": "Grad", "%": "Prozent", "kWh": "Kilowattstunden",
        "Wh": "Wattstunden", "kW": "Kilowatt", "W": "Watt", "V": "Volt", "mA": "Milliampere", "A": "Ampere",
        "km/h": "Kilometer pro Stunde", "m/s": "Meter pro Sekunde", "hPa": "Hektopascal", "lx": "Lux",
        "µg/m³": "Mikrogramm pro Kubikmeter", "m³": "Kubikmeter", "m²": "Quadratmeter", "mm": "Millimeter",
        "cm": "Zentimeter", "km": "Kilometer", "m": "Meter", "min": "Minuten", "h": "Stunden", "kg": "Kilogramm",
        "l": "Liter", "dB": "Dezibel", "€": "Euro",
    },
    "en": {
        "°C": "degrees", "°F": "degrees Fahrenheit", "°": "degrees", "%": "percent", "kWh": "kilowatt hours",
        "Wh": "watt hours", "kW": "kilowatts", "W": "watts", "V": "volts", "mA": "milliamps", "A": "amps",
        "km/h": "kilometers per hour", "m/s": "meters per second", "hPa": "hectopascals", "lx": "lux",
        "µg/m³": "micrograms per cubic meter", "m³": "cubic meters", "m²": "square meters", "mm": "millimeters",
        "cm": "centimeters", "km": "kilometers", "m": "meters", "min": "minutes", "h": "hours", "kg": "kilograms",
        "l": "liters", "dB": "decibels", "€": "euros",
    },
}  # fmt: skip


def german(n: int) -> str:
    if n < 20:
        return DE_ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return ("ein" if ones == 1 else DE_ONES[ones]) * bool(ones) + "und" * bool(ones) + DE_TENS[tens]
    for size, word in ((1000, "tausend"), (100, "hundert")):
        if n >= size:
            if 1100 <= n < 2000:  # years, and spoken like this for everything else as well
                size, word = 100, "hundert"
            count, rest = divmod(n, size)
            return ("ein" if count == 1 else german(count)) + word + (german(rest) if rest else "")
    raise ValueError(n)


def english(n: int) -> str:
    if n < 20:
        return EN_ONES[n]
    if n < 100:
        return EN_TENS[n // 10] + (f"-{EN_ONES[n % 10]}" if n % 10 else "")
    size, word = (1000, "thousand") if n >= 1000 else (100, "hundred")
    return f"{english(n // size)} {word}" + (f" {english(n % size)}" if n % size else "")


def ordinal(match: re.Match) -> str:
    n, before = int(match[2]), match[1]
    irregular = {1: "erst", 3: "dritt", 7: "siebt", 8: "acht"}
    stem = irregular.get(n) or german(n) + ("t" if n < 20 else "st")
    return f"{before}{stem}{'e' if before.strip().lower() == 'der' else 'en'} {match[3]}"


def write_out(text: str, language: str) -> str:
    """German and English. Other languages stay as they are."""
    code = re.split(r"[-_]", language)[0].lower()
    if code not in UNITS:
        return text
    units, words = UNITS[code], german if code == "de" else english
    decimal, thousands, point = (",", r"\.", "Komma") if code == "de" else (r"\.", ",", "point")
    if code == "de":
        text = re.sub(rf"(\b[Dd]er |)\b(3[01]|[12]?\d)\.\s?({MONTHS})\b", ordinal, text)
        text = re.sub(
            r"(?<![\d:.,])([01]?\d|2[0-3]):([0-5]\d)(?:\s?Uhr)?(?![\d:])",
            lambda m: (
                f"{'ein' if int(m[1]) == 1 else german(int(m[1]))} Uhr" + (f" {german(int(m[2]))}" if int(m[2]) else "")
            ),
            text,
        )
        text = re.sub(r"(\d),(\d\d)\s?(?:€|Euro\b)", lambda m: f"{m[1]} Euro" + (f" {int(m[2])}" if int(m[2]) else ""), text)
    text = re.sub(rf"(?<=\d){thousands}(?=\d{{3}}(?!\d))", "", text)
    pattern = "|".join(re.escape(u) for u in sorted(units, key=len, reverse=True))

    def unit(match: re.Match) -> str:
        name = units[match[2]]
        if re.search(r"(?<![\d.,])1$", text[: match.start(2)].rstrip()):  # one of it
            name = re.sub(r"(?<=[nN]de|ute)n$", "", name) if code == "de" else re.sub(r"s\b", "", name, count=1)
        return f"{match[1]} {name}"

    text = re.sub(rf"(\d)\s?({pattern})(?![\w/²³-])", unit, text)

    def number(match: re.Match) -> str:
        sign, whole, digits, noun = match.groups()
        result = words(int(whole))
        if digits:
            result += f" {point} " + " ".join(words(int(d)) for d in digits)
        elif code == "de" and whole == "1" and noun:
            result = "eine" if re.match(r"\s(?:Stunde|Minute|Sekunde|Woche|Kilowattstunde|Wattstunde)\b", noun) else "ein"
        return f"{'minus ' if sign else ''}{result}{noun or ''}"

    return re.sub(rf"(?<![\w.,:])([-−])?(\d{{1,6}})(?:{decimal}(\d{{1,4}}))?(?![.,:]?\d|\w)(\s[A-ZÄÖÜ]\w+)?", number, text)
