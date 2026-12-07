from app.services.transcription import DeepgramProvider


def test_parse_response_extracts_full_text_and_segments():
    fake_response = {
        "results": {
            "channels": [{"alternatives": [{"transcript": "Hello there. How are you?"}]}],
            "utterances": [
                {"speaker": 0, "start": 0.0, "end": 1.2, "transcript": "Hello there."},
                {"speaker": 1, "start": 1.3, "end": 2.5, "transcript": "How are you?"},
            ],
        }
    }
    result = DeepgramProvider._parse_response(fake_response)

    assert result.full_text == "Hello there. How are you?"
    assert len(result.segments) == 2
    assert result.segments[0].speaker == "Speaker 0"
    assert result.segments[1].text == "How are you?"


def test_parse_response_handles_no_channels():
    result = DeepgramProvider._parse_response({"results": {}})
    assert result.full_text == ""
    assert result.segments == []


def test_parse_response_handles_no_utterances():
    fake_response = {
        "results": {
            "channels": [{"alternatives": [{"transcript": "Just one blob of text."}]}],
        }
    }
    result = DeepgramProvider._parse_response(fake_response)
    assert result.full_text == "Just one blob of text."
    assert result.segments == []
