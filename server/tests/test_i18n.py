from __future__ import annotations

import pytest

from aetherguard.config import load_config
from aetherguard.i18n import _TEXTS, LANGUAGES, Translator

from .test_engine import feed, make_engine


def test_all_languages_have_same_keys():
    ref = set(_TEXTS["en"])
    for lang in LANGUAGES:
        assert set(_TEXTS[lang]) == ref, lang


def test_translator_params_and_fallbacks():
    it = Translator("it")
    assert it("presence.body", zones="Cucina", delay="30") == "Movimento in Cucina. Allarme tra 30s se non disinserisci."
    assert it.label("pet") == "animale"
    assert it.label("unknown_label") == "unknown_label"
    assert it.by("app") == "l'app"
    assert it("missing.key") == "missing.key"


def test_unsupported_language_rejected(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[server]\nlanguage = "xx"\n', encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(p)


def test_default_zone_follows_language(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[server]\nlanguage = "it"\n', encoding="utf-8")
    assert load_config(p).zones[0].name == "Casa"
    assert load_config(None).zones[0].name == "Home"


async def test_notifications_in_italian(cfg, clock):
    cfg.server.language = "it"
    eng = make_engine(cfg, clock)
    assert await eng.arm()
    await feed(eng, clock, 5, False)
    await feed(eng, clock, 5, True)
    assert eng.notifier.sent[-1].title == "Presenza rilevata"
    assert "Soggiorno" in eng.notifier.sent[-1].body
