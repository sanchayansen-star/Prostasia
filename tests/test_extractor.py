from agent import extractor


def test_death_certificate_fields(store):
    doc = next(d for d in store.all("documents") if d["type"] == "DEATH_CERTIFICATE")
    e = extractor.extract(doc)
    assert e.deceased_name and e.date_of_death
    assert "cause" not in e.model_dump_json().lower()


def test_injection_is_flagged_whatever_the_model_says(store):
    letters = [d for d in store.all("documents") if d["type"] == "LETTER"]
    assert any(extractor.extract(d).instruction_like_text for d in letters)


def test_invoice_amount_in_pence(store):
    doc = next(d for d in store.all("documents") if d["type"].startswith("INVOICE_"))
    assert extractor.extract(doc).amount_pence == doc["amount_pence"]
