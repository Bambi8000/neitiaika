"""Päivämäärän teksti ja paikallisen puhekirjaston katkelmat."""

from neitiaika import english_number, finnish_number

WEEKDAYS_FI = ("maanantai", "tiistai", "keskiviikko", "torstai", "perjantai", "lauantai", "sunnuntai")
WEEKDAYS_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS_FI = ("tammikuuta", "helmikuuta", "maaliskuuta", "huhtikuuta", "toukokuuta", "kesäkuuta",
             "heinäkuuta", "elokuuta", "syyskuuta", "lokakuuta", "marraskuuta", "joulukuuta")
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
ORDINALS_FI = (
    "ensimmäinen", "toinen", "kolmas", "neljäs", "viides", "kuudes", "seitsemäs", "kahdeksas", "yhdeksäs", "kymmenes",
    "yhdestoista", "kahdestoista", "kolmastoista", "neljästoista", "viidestoista", "kuudestoista", "seitsemästoista",
    "kahdeksastoista", "yhdeksästoista", "kahdeskymmenes", "kahdeskymmenesensimmäinen", "kahdeskymmenestoinen",
    "kahdeskymmeneskolmas", "kahdeskymmenesneljäs", "kahdeskymmenesviides", "kahdeskymmeneskuudes",
    "kahdeskymmenesseitsemäs", "kahdeskymmeneskahdeksas", "kahdeskymmenesyhdeksäs", "kolmaskymmenes", "kolmaskymmenesensimmäinen",
)
ORDINALS_EN = (
    "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
    "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth",
    "twentieth", "twenty first", "twenty second", "twenty third", "twenty fourth", "twenty fifth", "twenty sixth",
    "twenty seventh", "twenty eighth", "twenty ninth", "thirtieth", "thirty first",
)


def integer_words(value, language="fi"):
    if not 0 <= value <= 9999:
        raise ValueError("Luvun pitää olla välillä 0–9999.")
    if value < 60:
        return (english_number if language == "en" else finnish_number)(value)
    if value < 100:
        tens, ones = divmod(value, 10)
        if language == "en":
            return ("sixty", "seventy", "eighty", "ninety")[tens - 6] + (" " + english_number(ones) if ones else "")
        return finnish_number(tens) + "kymmentä" + (finnish_number(ones) if ones else "")
    base = 1000 if value >= 1000 else 100
    count, remainder = divmod(value, base)
    if language == "en":
        prefix = english_number(count) + (" thousand" if base == 1000 else " hundred")
        return prefix + (" " + integer_words(remainder, language) if remainder else "")
    prefix = ("tuhat" if base == 1000 else "sata") if count == 1 else finnish_number(count) + ("tuhatta" if base == 1000 else "sataa")
    return prefix + (integer_words(remainder, language) if remainder else "")


def date_phrase(moment, language="fi"):
    if language == "en":
        return (f"Today is {WEEKDAYS_EN[moment.weekday()]}, {MONTHS_EN[moment.month - 1]} "
                f"{ORDINALS_EN[moment.day - 1]}, {integer_words(moment.year, 'en')}.")
    return (f"Tänään on {WEEKDAYS_FI[moment.weekday()]}, {ORDINALS_FI[moment.day - 1]} "
            f"{MONTHS_FI[moment.month - 1]} {integer_words(moment.year)}.")


def date_fragment_texts():
    return {
        "prefix-date": "Tänään on,",
        **{f"weekday-{i}": word + "," for i, word in enumerate(WEEKDAYS_FI)},
        **{f"month-{i + 1:02d}": word + "," for i, word in enumerate(MONTHS_FI)},
        **{f"day-{i + 1:02d}": word + "," for i, word in enumerate(ORDINALS_FI)},
        **{f"number-{i:02d}": integer_words(i) + "," for i in range(60, 100)},
        **{f"hundred-{i}": integer_words(i) + "," for i in range(100, 1000, 100)},
        **{f"thousand-{i}": integer_words(i) + "," for i in range(1000, 10000, 1000)},
    }


def date_fragment_names(moment):
    names = ["prefix-date", f"weekday-{moment.weekday()}", f"day-{moment.day:02d}", f"month-{moment.month:02d}"]
    year = moment.year
    thousands, year = divmod(year, 1000)
    if thousands:
        names.append(f"thousand-{thousands * 1000}")
    hundreds, year = divmod(year, 100)
    if hundreds:
        names.append(f"hundred-{hundreds * 100}")
    if year:
        names.append(f"number-{year:02d}")
    return names
