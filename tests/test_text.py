from answerpatch.text import normalize, overlap_score, split_sentences, tokens


def test_normalize_and_tokens():
    assert normalize("Hello, World!") == "hello world"
    assert tokens("Hello, hello world") == {"hello", "world"}


def test_split_sentences():
    assert split_sentences("One sentence. Two sentences!\nThree?") == ["One sentence.","Two sentences!","Three?"]


def test_overlap_is_bounded():
    score=overlap_score("support available monday friday","support is available monday to friday")
    assert 0.0 < score <= 1.0
