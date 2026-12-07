from app.agents.graph import ALL_AGENT_CLASSES, build_provenance


def test_build_provenance_includes_model_and_provider():
    provenance = build_provenance()
    assert "llm_model" in provenance
    assert "llm_provider" in provenance
    assert "transcription_provider" in provenance
    assert "generated_at" in provenance


def test_build_provenance_includes_every_agent_prompt_version():
    provenance = build_provenance()
    versions = provenance["agent_prompt_versions"]

    expected_agent_names = {cls.name for cls in ALL_AGENT_CLASSES}
    assert set(versions.keys()) == expected_agent_names
    for agent_name, version in versions.items():
        assert version, f"Agent '{agent_name}' has an empty PROMPT_VERSION"


def test_build_provenance_generated_at_is_iso_timestamp():
    from datetime import datetime

    provenance = build_provenance()
    # Must not raise -- proves it's a real parseable ISO 8601 timestamp,
    # not just some arbitrary string.
    datetime.fromisoformat(provenance["generated_at"])


def test_build_provenance_calls_produce_different_timestamps():
    import time

    first = build_provenance()
    time.sleep(0.01)
    second = build_provenance()
    assert first["generated_at"] != second["generated_at"]


def test_provenance_is_stable_for_agent_versions_within_same_call():
    """Two provenance builds without any prompt change should report
    identical prompt versions -- this is what makes the manifest useful
    for diffing between two meetings' runs."""
    first = build_provenance()
    second = build_provenance()
    assert first["agent_prompt_versions"] == second["agent_prompt_versions"]
