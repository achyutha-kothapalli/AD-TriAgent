import json

from app.scenarios.readiness import corpus_ready


def test_readiness_waits_until_every_indexed_scenario_exists(tmp_path) -> None:
    (tmp_path / "index.json").write_text(json.dumps([{"id": "scenario-001"}, {"id": "scenario-002"}]))
    (tmp_path / "scenario-001.json").write_text("{}")

    assert not corpus_ready(tmp_path)
    (tmp_path / "scenario-002.json").write_text("{}")
    assert corpus_ready(tmp_path)


def test_readiness_rejects_empty_duplicate_and_unsafe_ids(tmp_path) -> None:
    index = tmp_path / "index.json"
    for data in ([], [{"id": "scenario-../x"}], [{"id": "scenario-001"}] * 2, [{"id": []}]):
        index.write_text(json.dumps(data))
        assert not corpus_ready(tmp_path)
    index.write_text("invalid json")
    assert not corpus_ready(tmp_path)
