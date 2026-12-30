from __future__ import annotations

from xtz.ingest import ingest_paste
from xtz.retrieval import relevant_enough, search


def test_retrieval_finds_matching_source(app) -> None:
    conn = app.state.db
    ingest_paste(
        conn,
        "Opening hours",
        "The reading room is open Tuesday to Saturday from 10:00 to 18:00 and closed on Mondays.",
    )
    ingest_paste(
        conn,
        "Gift cards",
        "Gift cards are sold at the front desk and never expire.",
    )
    hits = search(conn, "When is the reading room open?")
    assert hits
    assert "reading room" in hits[0].content.lower()
    assert relevant_enough("When is the reading room open?", hits)


def test_retrieval_rejects_unrelated_question(app) -> None:
    conn = app.state.db
    hits = search(conn, "What is the orbital period of Neptune?")
    assert not relevant_enough("What is the orbital period of Neptune?", hits)
