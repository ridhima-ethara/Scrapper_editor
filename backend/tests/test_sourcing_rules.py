from sourcing import assess_video, is_text_risky, query_variants, requires_animation


def test_animation_is_blocked_by_default():
    risky, term = is_text_risky("Funny animated short film", "Channel", "", allow_animated=False)
    assert risky is True
    assert term in {"animated", "animation"}


def test_animation_is_allowed_when_requirement_explicitly_requests_it():
    assert requires_animation("Need an animated cartoon sequence with speaking characters") is True
    risky, term = is_text_risky("Animated cartoon dialogue scene", "Channel", "", allow_animated=True)
    assert risky is False
    assert term == ""


def test_query_variants_default_to_non_animated_results():
    queries = query_variants("MULTI_SPEAKER_DIALOGUE", "Object & Character Speech", "Talking robot in a real warehouse", limit=2)
    assert queries
    assert all("-animation" in q and "-animated" in q for q in queries)


def test_query_variants_allow_animation_only_when_explicit():
    queries = query_variants("MULTI_SPEAKER_DIALOGUE", "Object & Character Speech", "Animated cartoon robot speaking", limit=2)
    assert queries
    assert any("animation" in q or "animated" in q for q in queries)
    assert all("-animation" not in q and "-animated" not in q for q in queries)


def test_query_variants_expand_for_large_discovery_batches():
    queries = query_variants(
        "PERSON_EMOTING",
        "Joy & Excitement",
        "Laughter celebration surprise gifts and positive emotion with authentic audio",
        limit=10,
    )
    assert len(queries) >= 6
    assert len(set(queries)) == len(queries)
    assert all("1080p" in query for query in queries)


def test_assess_video_accepts_1080p_audio_video():
    passed, reason = assess_video({
        "webpage_url": "https://www.youtube.com/watch?v=abc123",
        "duration": 45,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "asr": 48000,
        "acodec": "aac",
        "audio_channels": 2,
    })
    assert passed is True
    assert reason == ""


def test_assess_video_rejects_non_1080p_inputs():
    passed, reason = assess_video({
        "webpage_url": "https://www.youtube.com/watch?v=abc123",
        "duration": 45,
        "width": 1280,
        "height": 720,
        "fps": 30,
        "asr": 48000,
        "acodec": "aac",
        "audio_channels": 2,
    })
    assert passed is False
    assert "1080p" in reason


def test_assess_video_rejects_missing_audio():
    passed, reason = assess_video({
        "webpage_url": "https://www.youtube.com/watch?v=abc123",
        "duration": 45,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "asr": 0,
        "acodec": "none",
        "audio_channels": 0,
        "formats": [{"acodec": "none"}],
    })
    assert passed is False
    assert reason == "no audio track detected"


def test_assess_video_rejects_wrong_audio_sample_rate():
    passed, reason = assess_video({
        "webpage_url": "https://www.youtube.com/watch?v=abc123",
        "duration": 45,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "asr": 44100,
        "acodec": "aac",
        "audio_channels": 2,
    })
    assert passed is False
    assert "audio sample rate" in reason
