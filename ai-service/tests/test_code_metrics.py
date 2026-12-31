from evals.code_metrics import (
    count_avoid_word_hits,
    count_near_duplicates,
    is_cta_repeated_in_content,
    x_combined_length,
)


def test_x_combined_length_counts_content_hashtags_and_cta() -> None:
    post = {"platform": "X", "content": "Hello", "hashtags": ["dev", "#ops"], "cta": "Read more"}
    # "Hello #dev #ops Read more" -> 25 chars
    assert x_combined_length(post) == len("Hello #dev #ops Read more")


def test_is_cta_repeated_in_content() -> None:
    post_dup = {"content": "Short tip. Read the brief today.", "cta": "Read the brief"}
    post_clean = {"content": "Short tip without closing CTA.", "cta": "Read the brief"}
    assert is_cta_repeated_in_content(post_dup, ["Read the brief"]) is True
    assert is_cta_repeated_in_content(post_clean, ["Read the brief"]) is False


def test_count_near_duplicates_detects_similar_pairs() -> None:
    posts = [
        {"content": "Structured handoffs reduce waiting time across clinical teams every single day."},
        {"content": "Structured handoffs reduce waiting time across clinical teams every single shift."},
        {"content": "Completely unrelated post about weekend deployment tooling and preview URLs."},
    ]
    assert count_near_duplicates(posts, threshold=0.75) == 1


def test_count_avoid_word_hits_case_insensitive_word_boundary() -> None:
    posts = [
        {"content": "No miracle cure here.", "cta": "Try it", "hashtags": ["game-changer"]},
        {"content": "Miraculous is not exact match.", "cta": "Go", "hashtags": []},
    ]
    assert count_avoid_word_hits(posts, ["miracle", "game-changer"]) == 2
