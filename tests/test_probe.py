import pytest

from kgqa.probe import build_probe_query

DTU = "http://dbpedia.org/resource/Delhi_Technological_University"


def test_no_keyword():
    q = build_probe_query(DTU)
    assert DTU in q
    assert "CONTAINS" not in q


def test_keyword_city():
    q = build_probe_query(DTU, "city")
    assert '"city"' in q


def test_keyword_is_lowercased():
    q = build_probe_query(DTU, "City")
    assert '"city"' in q
    assert '"City"' not in q


def test_noise_filter():
    q = build_probe_query(DTU)
    assert "NOT IN" in q
    assert "wikiPageWikiLink" in q


def test_custom_limit():
    q = build_probe_query(DTU, limit=10)
    assert q.endswith("LIMIT 10")


def test_real_names_with_apostrophes_and_brackets_pass():
    build_probe_query("http://dbpedia.org/resource/Jacques-Charles_Dupont_de_l'Eure")
    build_probe_query("http://dbpedia.org/resource/Mark_Twain's_(Burlesque)_Autobiography_and_First_Romance")


def test_rejects_wrong_site():
    with pytest.raises(ValueError):
        build_probe_query("http://example.org/x")


def test_rejects_prefix_not_at_start():
    with pytest.raises(ValueError):
        build_probe_query("http://evil.org/?u=http://dbpedia.org/resource/X")


def test_rejects_angle_bracket():
    with pytest.raises(ValueError):
        build_probe_query(DTU + ">")


def test_rejects_space():
    with pytest.raises(ValueError):
        build_probe_query("http://dbpedia.org/resource/New Delhi")


def test_rejects_trailing_newline():
    with pytest.raises(ValueError):
        build_probe_query("http://dbpedia.org/resource/X\n")


def test_rejects_injection_keyword():
    with pytest.raises(ValueError):
        build_probe_query(DTU, 'city") } DROP')


def test_rejects_empty_keyword():
    with pytest.raises(ValueError):
        build_probe_query(DTU, "  ")