from sourcing import (
    assess_video,
    is_text_relevant,
    is_text_risky,
    query_variants,
    requires_animation,
    risk_term_allowlist,
)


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


def test_cinematic_emotion_queries_allow_movie_language():
    queries = query_variants(
        "CINEMATIC_EMOTION_CLIPS",
        "Sadness, Crying & Grief",
        "Need subtle realistic hollywood sadness and crying from different movies with clean cinematic visuals",
        limit=4,
    )
    assert queries
    assert any("movie" in query or "cinematic" in query for query in queries)
    assert all("-movie" not in query and "-scene" not in query for query in queries)


def test_immersive_sports_queries_allow_broadcast_language():
    queries = query_variants(
        "IMMERSIVE_SPORTS_CLIPS",
        "Swimming & Underwater Angles",
        "Professional sports clips with underwater race shots clean audio and wow moments",
        limit=4,
    )
    assert queries
    assert any("broadcast" in query or "replay" in query for query in queries)
    assert all("-broadcast" not in query and "-official" not in query for query in queries)


def test_cinematic_text_risk_allows_movie_scene_terms():
    allowed_terms = risk_term_allowlist(
        "CINEMATIC_EMOTION_CLIPS",
        "Realization & Emotional Turns",
        "Need a believable movie realization moment",
    )
    risky, term = is_text_risky(
        "Beautiful movie scene with emotional realization",
        "Movie Channel",
        "",
        allowed_terms=allowed_terms,
    )
    assert risky is False
    assert term == ""


def test_category_relevance_rejects_cross_category_results():
    relevant, reason = is_text_relevant(
        "IMMERSIVE_SPORTS_CLIPS",
        "Swimming & Underwater Angles",
        "Need immersive sports footage",
        "Tender movie breakup scene",
        "Film Moments",
        "cinematic emotional acting close up",
    )
    assert relevant is False
    assert reason


def test_category_relevance_accepts_matching_movie_scene():
    relevant, reason = is_text_relevant(
        "CINEMATIC_EMOTION_CLIPS",
        "Breakdowns & Mixed Transitions",
        "Need a layered emotional breakdown from a movie",
        "Heartbreaking movie scene with smiling before crying",
        "Cinema Vault",
        "subtle emotional acting and realistic breakdown",
    )
    assert relevant is True
    assert reason == ""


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
