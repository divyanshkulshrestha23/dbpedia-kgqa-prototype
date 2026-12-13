import pytest

from kgqa.probe import build_probe_query, probe_entity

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


PRESIDENT = "http://dbpedia.org/resource/President_of_France"


def test_incoming_direction():
    q = build_probe_query(PRESIDENT, direction="in")
    assert f"?s ?p <{PRESIDENT}>" in q
    assert "COUNT(DISTINCT ?s)" in q
    assert "GROUP BY ?p" in q


def test_incoming_keeps_noise_filter():
    q = build_probe_query(PRESIDENT, direction="in")
    assert "wikiPageWikiLink" in q


def test_incoming_with_keyword():
    q = build_probe_query(PRESIDENT, "Title", direction="in")
    assert 'FILTER(CONTAINS(LCASE(STR(?p)), "title"))' in q


def test_incoming_limit_is_last():
    q = build_probe_query(PRESIDENT, direction="in", limit=20)
    assert q.rstrip().endswith("ORDER BY DESC(?count)\nLIMIT 20")


def test_default_direction_is_outgoing():
    assert build_probe_query(DTU) == build_probe_query(DTU, direction="out")


def test_rejects_bad_direction():
    with pytest.raises(ValueError):
        build_probe_query(PRESIDENT, direction="both")


def test_probe_entity_bad_direction_is_data():
    out = probe_entity(PRESIDENT, direction="sideways")
    assert out["type"] == "error"
    assert out["query_sent"] is None
