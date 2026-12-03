"""A name carrying a diacritic must agree with its own passport.

A machine-readable zone holds only A-Z, so ICAO 9303 requires the transliterated form: a passport reading
Kröger prints KROEGER in its own zone. The subject check compares the name a screen was run on against the
name established from that zone, so without folding both sides EVERY European name carrying a mark disagrees
with its own document — the case escalates for a reason that belongs to the alphabet rather than to the
customer, and in the record that is indistinguishable from a real discrepancy.

Observed live: a synthetic passport left the Ö in place, ``ai_parse_document`` read the glyph back as an F,
and the name established from the zone was KFRGER. The screen ran on the printed name, the two disagreed,
and the gate blocked — correctly, on what it could see.

Run: ``python3 -m pytest tests/test_kyc_mrz_transliteration.py``.
"""
from __future__ import annotations

import datetime as dt
import os
import sys

from kyc.core.schemas import SubjectConfirmation

# The document generator lives outside the module (test-data only), so it is imported by path.
_GEN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), "internal", "synthetic_data")


def _subject(asserted: str, confirmed: str) -> SubjectConfirmation:
    return SubjectConfirmation(label="the name that was checked", asserted=asserted,
                               confirmed=confirmed, describes="sanctions check")


# ── the fold, on the reading side ──────────────────────────────────────────────────────────────────
def test_a_transliterated_zone_agrees_with_the_printed_name():
    """The two renderings of one name are one subject. Both directions, because either side may be the
    transliterated one depending on whether the screen ran on the page or on the zone."""
    for printed, zone in (("Hermann-Ernst Kröger", "KROEGER HERMANNERNST"),
                          ("Björn Ångström", "AANGSTROEM BJOERN"),
                          ("Jörg Müller-Weiß", "MUELLERWEISS JOERG"),
                          ("Łukasz Nowák", "NOWAK LUKASZ"),
                          ("Hermann-Ernst Kroeger", "KROEGER HERMANNERNST")):
        assert _subject(printed, zone).agrees, f"{printed!r} disagreed with its own document ({zone!r})"


def test_a_plain_ascii_name_is_unaffected():
    assert _subject("Lise Vandermeer", "VANDERMEER LISE").agrees


def test_folding_does_not_forgive_a_different_person():
    """The fold maps one letter to how that letter is written; it is not a similarity measure. A different
    word must still block, or the control stops meaning anything."""
    for asserted, confirmed, why in (
            ("Hermann-Ernst Kröger", "KROEGER HERMANN", "a missing given name"),
            ("Hermann-Ernst Kröger", "KROEGER HERMANNERNST FRANZ", "an extra name on the document"),
            ("Hermann-Ernst Kröber", "KROEGER HERMANNERNST", "a one-letter misspelling of the surname"),
            ("Youssef Amrani", "KROEGER HERMANNERNST", "somebody else entirely")):
        s = _subject(asserted, confirmed)
        assert not s.agrees, f"folding wrongly forgave {why}: {asserted!r} vs {confirmed!r}"
        assert s.unmet_reason()


# ── the fold, on the writing side (the rendered document) ──────────────────────────────────────────
def test_the_rendered_zone_uses_only_the_characters_the_standard_permits():
    sys.path.insert(0, _GEN)
    from generate_documents import _mrz

    for surname, given in (("Kröger", "Hermann-Ernst"), ("Ångström", "Björn"),
                           ("Müller-Weiß", "Jörg"), ("O'Brien", "Sean"), ("Nowák", "Łukasz")):
        line1, line2 = _mrz(surname, given, "NLX1234567", "NLD",
                            dt.date(1980, 1, 1), dt.date(2030, 1, 1), "M")
        for line in (line1, line2):
            assert len(line) == 44, f"a TD3 line must be 44 characters, got {len(line)}"
            illegal = [c for c in line if not (("A" <= c <= "Z") or c.isdigit() or c == "<")]
            assert not illegal, f"{surname} rendered illegal MRZ characters {illegal}: {line}"


def test_a_rendered_document_agrees_with_the_name_printed_on_it():
    """The end-to-end property: render the zone from a name, read a name back out of it, and the subject
    check must agree. This is the seam the live failure lived in — the generator and the reader were each
    self-consistent while disagreeing with each other."""
    sys.path.insert(0, _GEN)
    from generate_documents import _mrz
    from kyc.core.required_evidence import _read_mrz

    for surname, given in (("Kröger", "Hermann-Ernst"), ("Ångström", "Björn"), ("Vandermeer", "Lise")):
        line1, line2 = _mrz(surname, given, "NLX1234567", "NLD",
                            dt.date(1980, 1, 1), dt.date(2030, 1, 1), "M")
        read = _read_mrz(f"{line1}\n{line2}")
        assert read is not None, f"the rendered zone for {surname} could not be read back"
        _country, name_from_zone = read
        assert _subject(f"{given} {surname}", name_from_zone).agrees, (
            f"{given} {surname} disagreed with the zone rendered from it: {name_from_zone!r}")


def test_the_generator_folds_by_the_same_table_the_reader_does():
    """One table, both sides. A second copy is how one gains a letter and the other does not, and the effect
    is a customer whose own document disagrees with itself."""
    sys.path.insert(0, _GEN)
    from generate_documents import _transliterate
    from kyc.core.mrz_transliteration import mrz_transliterate

    for name in ("Kröger", "Ångström", "Þórsdóttir", "Đorđević", "Иванов"):
        assert _transliterate(name) == mrz_transliterate(name), f"the two disagree on {name!r}"


def test_the_standard_expands_rather_than_strips():
    """Unicode normalisation and the general-purpose transliterators DROP a diacritic (Kröger -> KROGER);
    the standard expands it (KROEGER). A stripped name is a different string from what the passport prints,
    so reaching for the obvious library call would leave the original defect in place."""
    from kyc.core.mrz_transliteration import mrz_transliterate

    for name, expanded in (("Kröger", "KROEGER"), ("Müller", "MUELLER"), ("Ångström", "AANGSTROEM"),
                           ("Øystein", "OEYSTEIN"), ("Þór", "THOR")):
        assert mrz_transliterate(name) == expanded, f"{name} did not expand as the standard requires"


def test_non_latin_scripts_are_covered():
    """A screening system reads documents issued in other scripts, and a name it cannot fold is a name whose
    subject cannot be confirmed."""
    from kyc.core.mrz_transliteration import mrz_transliterate

    assert mrz_transliterate("Иванов") == "IVANOV"
    assert mrz_transliterate("Παπαδόπουλος").startswith("PAPADOPO")


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
