"""ICAO 9303 Part 3 transliteration — how a name is written where only A-Z is available.

A travel document's machine-readable zone carries A-Z, 0-9 and the filler ``<`` and nothing else, so a name
containing anything else is TRANSLITERATED into that alphabet by a table the standard publishes. Every
passport office applies the same table: a document reading "Kröger" prints KROEGER in its own zone,
"Ångström" prints AANGSTROEM, "Þórsdóttir" prints THORSDOTTIR.

This matters here because the module confirms what a check was performed ON by comparing the name a screen
ran against with the name read from that zone. Without the table those two disagree for the same person on
every name carrying a mark, and the case escalates for a reason belonging to the alphabet rather than to the
customer — which in the record is indistinguishable from a real discrepancy.

**Expansion, not stripping.** Unicode normalisation (NFKD) and the general-purpose transliterators remove a
diacritic: Kröger becomes KROGER. The standard EXPANDS it: KROEGER. Those are different strings, so a
stripped name still disagrees with the document — the obvious library call is the wrong behaviour here, which
is why the table is carried rather than derived.

The mappings are the standard's published data, transcribed. They are not a similarity heuristic: each entry
maps one letter to how that same letter is written in the restricted alphabet, so folding never lets a
genuinely different name compare equal. Cyrillic, Greek and Arabic are included because a screening system
reads documents issued in them.

Source: ICAO Doc 9303 Part 3, Section 6 (Transliteration of Multinational Characters).
"""
from __future__ import annotations



# Latin letters carrying a diacritic or a ligature (German, Nordic, Slavic, Baltic, Maltese,
# Icelandic, Turkish). An apostrophe maps to nothing: the zone has no punctuation, so O'Brien
# becomes OBRIEN.
_LATIN: dict[str, str] = {
    "'": "", "À": "A", "Á": "A", "Â": "A", "Ã": "A", "Ä": "AE",
    "Å": "AA", "Æ": "AE", "Ç": "C", "È": "E", "É": "E", "Ê": "E",
    "Ë": "E", "Ì": "I", "Í": "I", "Î": "I", "Ï": "I", "Ð": "D",
    "Ñ": "N", "Ò": "O", "Ó": "O", "Ô": "O", "Õ": "O", "Ö": "OE",
    "Ø": "OE", "Ù": "U", "Ú": "U", "Û": "U", "Ü": "UE", "Ý": "Y",
    "Þ": "TH", "Ā": "A", "Ă": "A", "Ą": "A", "Ć": "C", "Ĉ": "C",
    "Ċ": "C", "Č": "C", "Ď": "D", "Đ": "D", "Ē": "E", "Ĕ": "E",
    "Ė": "E", "Ę": "E", "Ě": "E", "Ĝ": "G", "Ğ": "G", "Ġ": "G",
    "Ģ": "G", "Ĥ": "H", "Ħ": "H", "Ĩ": "I", "Ī": "I", "Ĭ": "I",
    "Į": "I", "İ": "I", "Ĳ": "IJ", "Ĵ": "J", "Ķ": "K", "Ĺ": "L",
    "Ļ": "L", "Ľ": "L", "Ŀ": "L", "Ł": "L", "Ń": "N", "Ņ": "N",
    "Ň": "N", "Ŋ": "N", "Ō": "O", "Ŏ": "O", "Ő": "O", "Œ": "OE",
    "Ŕ": "R", "Ŗ": "R", "Ř": "R", "Ś": "S", "Ŝ": "S", "Ş": "S",
    "Š": "S", "Ţ": "T", "Ť": "T", "Ŧ": "T", "Ũ": "U", "Ŭ": "U",
    "Ů": "U", "Ű": "U", "Ų": "U", "Ŵ": "W", "Ŷ": "Y", "Ÿ": "Y",
    "Ź": "Z", "Ż": "Z", "Ž": "Z", "ẞ": "SS",
}

# Cyrillic, per the standard's Latin equivalents (Russian, Bulgarian, Serbian, Ukrainian,
# Belarusian, Macedonian share most of the table).
_CYRILLIC: dict[str, str] = {
    "'": "", "Ё": "E", "Ђ": "D", "Ѓ": "G", "Є": "IE", "Ѕ": "DZ",
    "Ї": "I", "Ј": "J", "Љ": "LJ", "Њ": "NJ", "Ў": "U", "Џ": "DZ",
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E",
    "Ж": "ZH", "З": "Z", "И": "I", "Й": "I", "К": "K", "Л": "L",
    "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S",
    "Т": "T", "У": "U", "Ф": "F", "Х": "KH", "Ц": "TS", "Ч": "CH",
    "Ш": "SH", "Щ": "SHCH", "Ы": "Y", "Э": "E", "Ю": "IU", "Я": "IA",
    "Ѫ": "U", "Ґ": "G", "Һ": "C",
}

# Greek.
_GREEK: dict[str, str] = {
    "'": "", "Ά": "A", "Έ": "E", "Ή": "I", "Ί": "I", "Ό": "O",
    "Ύ": "Y", "Ώ": "O", "Α": "A", "Β": "B", "Γ": "G", "Δ": "D",
    "Ε": "E", "Ζ": "Z", "Η": "I", "Θ": "TH", "Ι": "I", "Κ": "K",
    "Λ": "L", "Μ": "M", "Ν": "N", "Ξ": "X", "Ο": "O", "Π": "P",
    "Ρ": "P", "Σ": "S", "Τ": "T", "Υ": "Y", "Χ": "CH", "Ψ": "PS",
    "Ω": "O", "Ϊ": "I", "Ϋ": "Y",
}

# Arabic.
_ARABIC: dict[str, str] = {
    "'": "", "ء": "", "ا": "A", "ب": "B", "ة": "P", "ت": "T",
    "ث": "XTH", "ج": "J", "ح": "XH", "خ": "XKH", "د": "D", "ذ": "XDH",
    "ر": "R", "ز": "Z", "س": "S", "ش": "XSH", "ص": "XSS", "ض": "XDZ",
    "ط": "XTT", "ظ": "XZZ", "ع": "E", "غ": "G", "ف": "F", "ق": "Q",
    "ك": "K", "ل": "L", "م": "M", "ن": "N", "ه": "H", "و": "W",
    "ى": "XAY", "ي": "Y", "ً": "F", "ٌ": "N", "ٍ": "K", "َ": "A",
    "ُ": "U", "ِ": "I", "ْ": "O", "ٰ": "", "ٱ": "XXA", "ٹ": "XXT",
    "ټ": "XRT", "پ": "P", "ځ": "XKE", "څ": "XXH", "چ": "XC", "ڈ": "XXD",
    "ډ": "XDR", "ڑ": "XXR", "ړ": "XRR", "ږ": "XRX", "ژ": "XJ", "ښ": "XXS",
    "ک": "XKK", "ګ": "XXK", "ڭ": "XNG", "گ": "XGG", "ں": "XNN", "ڼ": "XXN",
    "ھ": "XDO", "ۀ": "XYH", "ہ": "XXG", "ۂ": "XGE", "ۃ": "XTG", "ی": "XYA",
    "ۍ": "XXY", "ې": "Y", "ے": "XYB", "ۓ": "XBE",
}

# One table for every script, because a reader should not have to know which alphabet a name came from.
MRZ_TRANSLITERATION: dict[str, str] = {**_LATIN, **_CYRILLIC, **_GREEK, **_ARABIC}


def mrz_transliterate(text: str | None) -> str:
    """``text`` upper-cased and transliterated into the A-Z the machine-readable zone permits.

    Characters the standard does not map are passed through, so a caller that must produce a zone still
    filters to the legal alphabet afterwards — dropping them here would silently shorten a name.
    """
    return "".join(MRZ_TRANSLITERATION.get(c, c) for c in (text or "").upper())
