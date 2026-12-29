"""Tests for Creovue SEO module."""

from unittest.mock import MagicMock, patch

from Creovue.models.seo import (
    categorize_keywords,
    clean_keyword,
    filter_stopwords,
    get_keyword_variations,
    get_seo_recommendations,
)


def test_clean_and_filter_keywords():
    assert clean_keyword("  Python! SEO? ") == "python seo"
    assert clean_keyword(None) == ""
    filtered = filter_stopwords(["the", "python", "and", "seo", "a"])
    assert filtered == ["python", "seo"]


def test_keyword_variations_and_categorization():
    variations = get_keyword_variations("flask")
    assert "how to flask" in variations
    assert "flask tutorial" in variations

    categorized = categorize_keywords(["how to code", "best laptop", "creovue"])
    assert "how to code" in categorized["informational"]
    assert "best laptop" in categorized["commercial"]
    assert "creovue" in categorized["navigational"]


def test_get_seo_recommendations_empty_keyword():
    res = get_seo_recommendations("   ")
    assert "error" in res


def test_get_seo_recommendations_with_mocked_youtube_search():
    mock_suggestions = MagicMock()
    mock_suggestions.get.return_value = {"result": ["python tutorial", "python flask", "learn python"]}
    with patch("Creovue.models.seo.Suggestions", return_value=mock_suggestions):
        res = get_seo_recommendations("python", include_competition=False)
        assert res["primary_keyword"] == "python"
        assert "python tutorial" in res["tags"]
        assert len(res["tips"]) > 0
