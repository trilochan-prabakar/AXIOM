from answerpatch.retrieval import rank_chunks


def test_retrieval_ranks_relevant_chunks_first():
    chunks = [
        {"id": 1, "content": "The support team is available Monday to Friday."},
        {"id": 2, "content": "The office address is in Chennai."},
        {"id": 3, "content": "Support requests receive a response within two days."},
    ]
    results = rank_chunks("support response time", chunks)
    assert results
    assert results[0]["id"] == 3
    assert all("score" in result for result in results)


def test_retrieval_returns_empty_for_no_overlap():
    assert rank_chunks("quantum entanglement", [{"id": 1, "content": "Support hours are weekdays."}]) == []
