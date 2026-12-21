from agent import comms, retrieval


def test_retrieval_finds_the_right_section():
    top = [p.section for p in retrieval.search("health and welfare LPA bank accounts", k=3)]
    assert "BP-3.2" in top


def test_reading_ease_prefers_short_sentences():
    assert comms.reading_ease("We will pay you. It is done.") > comms.reading_ease(
        "Notwithstanding the aforementioned considerations, administrative determinations "
        "regarding disbursement necessitate comprehensive verification.")
