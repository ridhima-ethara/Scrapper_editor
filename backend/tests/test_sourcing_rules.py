from sourcing import (
    assess_video,
    is_text_relevant,
    is_text_risky,
    normalize_media_metadata,
    query_variants,
    requires_animation,
    risk_term_allowlist,
    score_text_relevance,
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
    assert any("good news reaction" in query or "joyful celebration reaction" in query for query in queries)


def test_query_variants_prioritize_natural_description_phrases():
    queries = query_variants(
        "MULTI_SPEAKER_DIALOGUE",
        "Two-Person Conversations",
        "Two people talking with distinct voices, accents, or speech patterns and natural dialogue",
        limit=4,
    )
    assert queries
    assert any("two people talking" in query for query in queries)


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


def test_two_person_conversation_rejects_gameplay_results():
    relevant, reason = is_text_relevant(
        "MULTI_SPEAKER_DIALOGUE",
        "Two-Person Conversations",
        "Two people talking with distinct voices and natural dialogue",
        "Dragon Age: Origins Walkthrough - Camp Conversations",
        "No Name Yet",
        "gameplay with no commentary",
    )
    assert relevant is False
    assert reason


def test_person_emoting_rejects_stock_style_results():
    relevant, reason = is_text_relevant(
        "PERSON_EMOTING",
        "Joy & Excitement",
        "Laughter celebration surprise gifts and good news reactions",
        "Happiness FREE 4K STOCK VIDEO",
        "Stock Footage Hub",
        "royalty free clip",
    )
    assert relevant is False
    assert reason in {"stock footage", "low relevance score (3)", "missing category-specific cues"}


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


def test_two_person_conversation_scores_real_dialogue_above_generic_accent_clip():
    strong = score_text_relevance(
        "MULTI_SPEAKER_DIALOGUE",
        "Two-Person Conversations",
        "Two people talking with distinct voices and natural dialogue",
        "Conversation between two people in a cafe",
        "Street Stories",
        "natural dialogue and talking",
    )
    weak = score_text_relevance(
        "MULTI_SPEAKER_DIALOGUE",
        "Two-Person Conversations",
        "Two people talking with distinct voices and natural dialogue",
        "FRENCH PEOPLE SPEAKING ENGLISH : OUR ACCENT",
        "Clara OnTheRoad",
        "",
    )
    assert strong > weak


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


def test_assess_video_uses_best_matching_format_when_top_level_fields_are_missing():
    meta = normalize_media_metadata({
        "webpage_url": "https://www.youtube.com/watch?v=abc123",
        "duration": 45,
        "width": 0,
        "height": 0,
        "fps": 0,
        "asr": 0,
        "acodec": "none",
        "audio_channels": 0,
        "formats": [
            {"width": 1920, "height": 1080, "fps": 30, "asr": 48000, "acodec": "aac", "audio_channels": 2},
        ],
    })
    passed, reason = assess_video(meta)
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
