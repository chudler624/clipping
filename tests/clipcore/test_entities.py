"""Entity audit: separate verified, probable and unresolved names; never auto-replace on resemblance alone."""
from clipcore import entities as N

GLOSSARY = {"Higgsfield": ["Hicksville", "Hicksfield"], "AppLovin": ["Apple Lavin", "Applovin"], "20VC": []}
EVIDENCE = {"Higgsfield": ["campaign brief", "source file name"], "AppLovin": [], "20VC": ["campaign brief"],
            "Harry Stebbings": ["campaign brief"]}


def test_extract_skips_sentence_initial_capitals_and_finds_mid_sentence_names():
    ents = N.extract("So we talked to Hicksville and Apple Lavin about it. Then Chad said nothing.")
    texts = [e["text"] for e in ents]
    assert "Hicksville" in texts and "Apple Lavin" in texts and "Chad" in texts
    assert "So" not in texts and "Then" not in texts


def test_alias_with_corroborated_canonical_is_probable_until_audio_confirms():
    r = N.audit("We built Hicksville in a year.", GLOSSARY, EVIDENCE)
    e = next(x for x in r["entities"] if x["text"] == "Hicksville")
    assert e["status"] == "probable_correction" and e["canonical"] == "Higgsfield"
    r2 = N.audit("We built Hicksville in a year.", GLOSSARY, EVIDENCE, audio_confirmed={"Hicksville": "Higgsfield"})
    e2 = next(x for x in r2["entities"] if x["text"] == "Hicksville")
    assert e2["status"] == "verified_correction"


def test_alias_whose_canonical_has_no_independent_evidence_stays_probable_even_with_audio_confirmation():
    r = N.audit("Then Apple Lavin bought it.", GLOSSARY, EVIDENCE, audio_confirmed={"Apple Lavin": "AppLovin"})
    e = next(x for x in r["entities"] if x["text"] == "Apple Lavin")
    assert e["status"] == "probable_correction"            # AppLovin is in the glossary but nothing outside the ASR backs it


def test_unknown_capitalised_name_is_unresolved_and_blocks_when_in_the_headline():
    r = N.audit("We hired Avina last year.", GLOSSARY, EVIDENCE, headline="Avina changed everything")
    e = next(x for x in r["entities"] if x["text"] == "Avina")
    assert e["status"] == "unresolved" and e["in_headline"] is True
    assert r["blocking"] and r["verdict"] == "blocked"


def test_unresolved_name_outside_headline_needs_review_not_block():
    r = N.audit("We hired Avina last year.", GLOSSARY, EVIDENCE, headline="Hiring changed everything")
    assert r["verdict"] == "needs_review" and not r["blocking"]


def test_verified_entities_pass():
    r = N.audit("Harry Stebbings asked about 20VC.", GLOSSARY, EVIDENCE)
    assert r["verdict"] == "clean"
    assert {e["status"] for e in r["entities"]} == {"verified"}


def test_fuzzy_resemblance_is_only_a_suggestion():
    r = N.audit("We met Higgsfeld yesterday.", GLOSSARY, EVIDENCE)
    e = next(x for x in r["entities"] if x["text"] == "Higgsfeld")
    assert e["status"] == "unresolved" and e["suggestion"] == "Higgsfield"   # never auto-applied


def test_low_confidence_words_are_reported():
    words = [{"word": "We", "p": 0.99}, {"word": "Avina", "p": 0.41}, {"word": "won.", "p": 0.97}]
    low = N.low_confidence(words, threshold=0.6)
    assert [w["word"] for w in low] == ["Avina"]


def test_audio_hint_makes_an_unknown_name_a_probable_correction_never_verified():
    r = N.audit("Then Higgs shipped it.", GLOSSARY, EVIDENCE, hints={"Higgs": "Higgsfield"}, headline="Higgs shipped it")
    e = next(x for x in r["entities"] if x["text"] == "Higgs")
    assert e["status"] == "probable_correction" and e["canonical"] == "Higgsfield" and e["hint"] is True
    assert r["verdict"] == "blocked"   # a probable (unconfirmed) spelling in the headline still blocks


def test_numbers_with_suffixes_and_common_acronyms_and_discourse_words_are_not_names():
    ents = [e["text"] for e in N.extract("He spent 30k and 50K on VFX and ARR grew 10x, 21st century. And so, Yeah, You're right.")]
    assert ents == []
    assert "20VC" in [e["text"] for e in N.extract("We told 20VC about it.")]
