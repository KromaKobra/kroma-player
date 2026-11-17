"""`fold()`: the one spelling the library and the query are compared in.

Each row of the table is a way a real library spells something that a person
types differently. Pure Python — no Qt, no database.
"""
from __future__ import annotations

import pytest

from app.search.normalize import core_title, fold, qualifier_count, squash, tokens


@pytest.mark.parametrize("raw, folded", [
    # Curly and straight apostrophes are deleted, not spaced: "dont" is one word.
    ("Don’t Wake Me Up", "dont wake me up"),
    ("Don't Wake Me Up", "dont wake me up"),
    ("Rock ‘n’ Roll", "rock n roll"),
    # Accents decompose and go.
    ("Beyoncé", "beyonce"),
    ("ÉCLAIR", "eclair"),
    ("ANAHĀTA", "anahata"),
    # Letters that are their own code point, which NFKD leaves alone.
    ("BRØWNS", "browns"),
    ("AVØ", "avo"),
    ("Æon", "aeon"),
    ("Straße", "strasse"),
    ("Łódź", "lodz"),
    # Punctuation is a separator; "&" reads as the word.
    ("AC/DC", "ac dc"),
    ("Skrillex & Diplo", "skrillex and diplo"),
    ("snake_case", "snake case"),
    ("100%", "100"),
    ("  lots   of\tspace  ", "lots of space"),
    # Scripts without case or accents pass through whole.
    ("東京", "東京"),
    ("Кино", "кино"),
    ("", ""),
    (None, ""),
])
def test_fold(raw, folded):
    assert fold(raw) == folded


def test_emoji_do_not_break_the_words_around_them():
    assert fold("Love 💖 Song").split() == ["love", "song"]
    assert fold("💖") == ""


def test_tokens_are_the_folded_words():
    assert tokens("Don’t Wake—Me UP") == ["dont", "wake", "me", "up"]


def test_squash_closes_the_spaces():
    assert squash(fold("AC/DC")) == "acdc"


@pytest.mark.parametrize("title, core, qualifiers", [
    ("Work It Out (Pink Panda Remix) (feat. Emelie Cyréus)", "work it out", 2),
    ("Work It Out (feat. Emelie Cyréus)", "work it out", 1),
    ("Kyoto", "kyoto", 0),
    ("Strobe - Club Edit", "strobe", 1),
    ("Strobe [Live]", "strobe", 1),
    # A hyphen inside a word is not a qualifier.
    ("Re-Wind", "re wind", 0),
    # A title that is nothing but a qualifier is its own core.
    ("(Intro)", "intro", 0),
    ("", "", 0),
])
def test_core_title(title, core, qualifiers):
    assert core_title(title) == core
    assert qualifier_count(title) == qualifiers
