"""
Video sourcing heuristics & validation.

Implements the layered filtering approach used by our reference yt-dlp pipeline:

    raw query
        -> category-aware query variants (positive hints + hard negatives)
        -> ytsearch flat results
        -> text-risk reject (title / channel / description regex)
        -> metadata enrichment (real width / height / fps / asr / duration)
        -> technical assessment (resolution, aspect, fps, sample rate, duration)
        -> dedupe + insert

Keep this module free of DB / network side effects so it can be unit-tested in
isolation.  ``cron_job.py`` orchestrates the I/O and calls into the helpers
here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

# ---------------------------------------------------------------------------
# Category-aware search hints
# ---------------------------------------------------------------------------
# For each category we list:
#   - positive: terms that PUSH the query toward usable raw footage
#   - negative: yt-dlp / YouTube `-term` negatives that PUSH AWAY from
#               compilations, promos, broadcasts, music videos etc.
# A small set of universal hard negatives is appended to every query.

UNIVERSAL_NEGATIVES = [
    "-shorts",
    "-trailer",
    "-teaser",
    "-promo",
    "-walkthrough",
    "-playthrough",
    "-livestream",
    "-reaction",
    "-lyrics",
    "-compilation",
    "-montage",
    "-meme",
    "-status",
    "-animation",
    "-animated",
    "-anime",
    "-cartoon",
    "-cgi",
]

CINEMATIC_EMOTION_CATEGORY = "CINEMATIC_EMOTION_CLIPS"
IMMERSIVE_SPORTS_CATEGORY = "IMMERSIVE_SPORTS_CLIPS"

# Subcategory groups that share the same intent profile
SPORTS_SUBCATEGORIES = {
    "Sports Gameplay", "Combat Sports", "Racing & Speed", "Water Sports",
    "Gymnastics & Acrobatics", "Track & Field", "Winter & Ice Sports",
    "Racket & Individual Sports", "Team & Field Sports",
    "Martial Arts & Fighting", "Extreme & Action Sports",
}

CINEMATIC_EMOTION_SUBCATEGORIES = {
    "Joy, Love & Infatuation",
    "Sadness, Crying & Grief",
    "Anger, Upset & Sarcasm",
    "Excitement & Emotional Release",
    "Realization & Emotional Turns",
    "Breakdowns & Mixed Transitions",
}

IMMERSIVE_SPORTS_SUBCATEGORIES = {
    "Swimming & Underwater Angles",
    "Gymnastics & Acrobatics",
    "Running, Track & Field",
    "Skating & Winter Sports",
    "Precision & Equipment Sports",
    "Team, Contact & Stadium Sports",
}

ANIMATED_SUBCATEGORIES = {
    "Object & Character Speech",
}

ANIMATION_KEYWORDS = (
    "animate", "animated", "animation", "anime", "cartoon", "cgi", "pixar", "3d render",
)

GENERIC_LABEL_STOPWORDS = {
    "and", "or", "the", "of", "with", "for", "in", "on", "at", "to", "from",
    "speech", "sounds", "effects", "contexts", "settings", "clips", "moments",
}

SPEECH_TERMS = (
    "talk", "talking", "speak", "speaking", "conversation", "dialogue", "chat",
    "discussion", "interview", "monologue", "speech", "narration", "voiceover",
    "voice over", "presenting", "presentation", "debate",
)

EMOTION_TERMS = (
    "emotion", "emotional", "reaction", "expression", "happy", "happiness", "joy",
    "excited", "excitement", "laugh", "laughter", "cry", "crying", "tears",
    "grief", "sad", "sadness", "angry", "anger", "furious", "frustrated",
    "fear", "scared", "surprised", "surprise", "disgust", "uncomfortable",
    "hugging", "smiling", "screaming", "cheering",
    "joyful", "overjoyed", "thrilled", "elated", "delighted", "ecstatic",
    "heartbroken", "devastated", "upset", "shocked", "horrified", "outraged",
    "nervous", "anxious", "overwhelmed", "moved", "touched", "astonished",
    "good news", "bad news", "reveal", "announcement", "birthday",
)

HUMAN_REACTION_TERMS = (
    "reaction", "reacts", "reacting", "expression", "face", "facial", "eyes",
    "smile", "smiling", "laugh", "laughing", "cry", "crying", "tears", "hug",
    "hugging", "jumping", "cheering", "gasp", "gasping", "scream", "screaming",
    "celebration", "celebrating", "surprised", "shock", "startled", "wincing",
    "recoiling", "cringing",
)

ACTION_CONTEXT_TERMS = (
    "sport", "sports", "athlete", "action", "race", "racing", "fight", "fighting",
    "match", "competition", "tournament", "championship", "training", "sparring",
    "dance", "choreography", "stunt", "parkour", "skateboarding", "surfing",
    "boxing", "mma", "wrestling", "cycling", "running", "swimming", "skiing",
    "gymnastics", "rowing", "badminton", "tennis", "archery", "golf", "climbing",
    "bmx", "freerunning", "skate", "skater", "trail", "downhill", "slalom",
    "motocross", "drift", "drifting", "jump", "flip", "trick", "raw run",
    "speed", "mph", "kph", "km/h", "sprint", "dash", "obstacle",
)

SOUND_CONTEXT_TERMS = (
    "audio", "sound", "sounds", "ambient", "foley", "sizzle", "sizzling",
    "impact", "collision", "footstep", "footsteps", "rain", "wind", "thunder",
    "kitchen", "cooking", "mechanical", "engine", "gears", "tool", "buzzing",
    "crackling", "dripping", "whisper", "asmr",
    "crash", "slam", "bounce", "bang", "thud", "crack", "pop", "click",
    "splash", "drip", "tap", "rattle", "rumble", "hiss", "squeak", "roar",
    "effect", "sfx", "noise", "recording",
)

COMMON_OFF_TOPIC_TERMS = (
    "walkthrough", "playthrough", "gaming", "gameplay", "video game", "tutorial",
    "how to", "lesson", "review", "explained", "recap", "demo reel",
    "acting reel", "commercial demo", "fan edit", "meme", "status",
)

CATEGORY_BLOCKED_TERMS: dict[str, tuple[str, ...]] = {
    "AV_SYNC_SOUND_EFFECTS": (
        "music video", "lyric video", "royalty free", "free download",
        "sound effect pack", "sound effects pack", "template",
    ),
    "MULTI_SPEAKER_DIALOGUE": COMMON_OFF_TOPIC_TERMS + (
        "voice acting demo", "dub", "dubbed", "subtitled conversation",
    ),
    "HIGH_MOTION_ACTION": COMMON_OFF_TOPIC_TERMS + (
        "podcast", "interview", "talk show", "news panel",
    ),
    "PERSON_EMOTING": (
        "stock footage", "royalty free", "green screen", "greenscreen",
        "template", "meme", "status",
    ),
}

SUBCATEGORY_REQUIRED_GROUPS: dict[str, tuple[tuple[str, ...], ...]] = {
    "Two-Person Conversations": (
        ("two people", "two person", "pair", "between two", "conversation", "dialogue", "interview", "chat"),
        SPEECH_TERMS,
    ),
    "Group Discussions & Meetings": (
        ("group", "meeting", "panel", "roundtable", "discussion", "debate"),
        SPEECH_TERMS,
    ),
    "Accents & Dialects": (
        ("accent", "accents", "dialect", "dialects"),
        SPEECH_TERMS,
    ),
    "Narration & Voiceover": (
        ("narration", "narrator", "voiceover", "voice over", "off-screen", "monologue"),
    ),
    "Comedy & Performance Speech": (
        ("comedy", "comedian", "stand up", "stand-up", "improv", "sketch"),
        SPEECH_TERMS,
    ),
    "News & Professional Speech": (
        ("news", "anchor", "press conference", "courtroom", "briefing", "presentation"),
        SPEECH_TERMS,
    ),
    "Speaking Contexts & Settings": (
        ("interview", "podcast", "lecture", "sermon", "testimony", "tour guide", "street", "speaker"),
        SPEECH_TERMS,
    ),
    "Professional Service Interactions": (
        ("doctor", "patient", "barista", "customer", "therapist", "client", "mechanic", "agent", "hairdresser"),
        SPEECH_TERMS,
    ),
    "Dialogue with Background Sound Effects": (
        SPEECH_TERMS,
        ("alarm", "honk", "crying", "ringing", "crash", "background noise", "sound effect", "sirens"),
    ),
    "Emotional Monologue": (
        ("monologue", "speech", "confession", "eulogy", "apology", "address"),
        EMOTION_TERMS,
    ),
    "Joy & Excitement": (
        ("joy", "happy", "happiness", "excited", "excitement", "celebration", "surprise", "good news", "laughter"),
        HUMAN_REACTION_TERMS,
    ),
    "Sadness & Grief": (
        ("sad", "sadness", "grief", "mourning", "heartbreak", "crying", "tears"),
        HUMAN_REACTION_TERMS,
    ),
    "Anger & Frustration": (
        ("anger", "angry", "rage", "furious", "frustration", "frustrated", "exasperated"),
        HUMAN_REACTION_TERMS,
    ),
    "Fear & Surprise": (
        ("fear", "scared", "horror", "shock", "surprise", "surprised", "startle", "startled"),
        HUMAN_REACTION_TERMS,
    ),
    "Complex & Mixed Emotions": (
        ("bittersweet", "conflicted", "mixed emotions", "nervous", "uneasy", "overwhelmed"),
        HUMAN_REACTION_TERMS,
    ),
    "Disgust & Discomfort": (
        ("disgust", "disgusted", "cringe", "cringing", "uncomfortable", "gagging", "wincing"),
        HUMAN_REACTION_TERMS,
    ),
}

CATEGORY_MIN_RELEVANCE_SCORE = {
    "AV_SYNC_SOUND_EFFECTS": 4,
    "MULTI_SPEAKER_DIALOGUE": 5,
    "HIGH_MOTION_ACTION": 5,
    "PERSON_EMOTING": 5,
    CINEMATIC_EMOTION_CATEGORY: 6,
    IMMERSIVE_SPORTS_CATEGORY: 6,
}

DESCRIPTION_STOPWORDS = {
    "a", "an", "and", "are", "around", "audio", "avoid", "be", "but", "by",
    "clear", "clean", "clip", "clips", "content", "core", "different", "driven",
    "feel", "focus", "for", "format", "from", "good", "handle", "high", "ideally",
    "immersive", "impactful", "intensity", "is", "it", "landscape", "maintaining",
    "minimal", "moments", "need", "only", "overall", "preferred", "professional",
    "quality", "realistic", "requirements", "resolution", "scene", "should", "shots",
    "sports", "strong", "style", "summary", "target", "that", "the", "their", "these",
    "this", "use", "using", "video", "videos", "visual", "while", "with", "wow",
}

SUBCATEGORY_QUERY_ALIASES: dict[str, list[str]] = {
    "Two-Person Conversations": ["two people talking", "conversation between two people", "natural dialogue between two people"],
    "Group Discussions & Meetings": ["group discussion", "meeting conversation", "panel discussion"],
    "Accents & Dialects": ["people speaking with accents", "regional accent conversation", "accented english conversation"],
    "Narration & Voiceover": ["documentary voiceover", "off screen narration", "voice over video"],
    "Comedy & Performance Speech": ["stand up comedy speech", "improv comedy dialogue", "comedian talking on stage"],
    "News & Professional Speech": ["press conference speech", "news interview", "courtroom statement"],
    "Speaking Contexts & Settings": ["street interview conversation", "podcast discussion", "lecture speech"],
    "Professional Service Interactions": ["doctor patient conversation", "barista customer interaction", "customer service conversation"],
    "Dialogue with Background Sound Effects": ["conversation with background noise", "dialogue with sound effects", "talking with alarms or traffic"],
    "Emotional Monologue": ["emotional speech", "tearful confession", "apology monologue"],
    "Joy & Excitement": ["good news reaction", "surprised happy reaction", "joyful celebration reaction"],
    "Sadness & Grief": ["crying reaction", "heartbreak reaction", "grief expression close up"],
    "Anger & Frustration": ["angry reaction", "frustrated outburst", "barely contained anger reaction"],
    "Fear & Surprise": ["shock reaction", "fear reaction", "startled expression"],
    "Complex & Mixed Emotions": ["bittersweet reaction", "conflicted emotional reaction", "nervous excitement reaction"],
    "Disgust & Discomfort": ["disgust reaction", "wincing expression", "cringe reaction"],
    "Racket & Individual Sports": ["badminton tennis archery rowing", "individual sports competition", "precision sports action"],
    "Joy, Love & Infatuation": ["romantic movie scene", "subtle smile close up", "cinematic affection reaction"],
    "Sadness, Crying & Grief": ["crying movie scene", "heartbreak cinematic reaction", "subtle grief acting close up"],
    "Anger, Upset & Sarcasm": ["argument movie scene", "sarcastic reaction close up", "barely contained anger acting"],
    "Excitement & Emotional Release": ["joyful cinematic reaction", "excited movie scene", "emotional release close up"],
    "Realization & Emotional Turns": ["realization movie scene", "emotional transition acting", "layered reaction close up"],
    "Breakdowns & Mixed Transitions": ["emotional breakdown scene", "smile before crying scene", "bittersweet cinematic acting"],
    "Swimming & Underwater Angles": ["underwater race perspective", "flip turn broadcast replay", "immersive swim start angle"],
    "Gymnastics & Acrobatics": ["vault landing broadcast", "floor routine slow motion", "acrobatics competition replay"],
    "Running, Track & Field": ["100m final broadcast", "track finish line replay", "hurdles slow motion race"],
    "Skating & Winter Sports": ["speed skating broadcast", "ski jump slow motion", "ice sports immersive replay"],
    "Precision & Equipment Sports": ["archery release slow motion", "rowing race ambient audio", "equipment impact sports replay"],
    "Team, Contact & Stadium Sports": ["stadium wow moment replay", "contact sports broadcast", "team sports cinematic slow motion"],
}

SUBCATEGORY_RELEVANCE_TERMS: dict[str, tuple[str, ...]] = {
    "Two-Person Conversations": ("two people", "two person", "conversation", "dialogue", "talking", "interview"),
    "Group Discussions & Meetings": ("group discussion", "meeting", "panel", "debate", "roundtable"),
    "Accents & Dialects": ("accent", "dialect", "speaking", "conversation"),
    "Narration & Voiceover": ("narration", "narrator", "voiceover", "voice over"),
    "Comedy & Performance Speech": ("comedy", "comedian", "stand up", "improv", "speech"),
    "News & Professional Speech": ("news", "press conference", "courtroom", "briefing", "presentation"),
    "Speaking Contexts & Settings": ("interview", "podcast", "lecture", "sermon", "testimony"),
    "Professional Service Interactions": ("doctor", "patient", "customer", "client", "conversation"),
    "Dialogue with Background Sound Effects": ("conversation", "dialogue", "background noise", "sound effect", "alarm"),
    "Emotional Monologue": ("monologue", "speech", "confession", "eulogy", "apology"),
    "Joy & Excitement": ("joy", "happy", "celebration", "surprise", "laughter", "good news"),
    "Sadness & Grief": ("crying", "grief", "sad", "tears", "mourning", "heartbreak"),
    "Anger & Frustration": ("angry", "anger", "frustration", "rage", "upset"),
    "Fear & Surprise": ("fear", "shock", "surprise", "startled", "horror"),
    "Complex & Mixed Emotions": ("bittersweet", "conflicted", "mixed emotions", "nervous", "overwhelmed"),
    "Disgust & Discomfort": ("disgust", "cringe", "wincing", "gagging", "uncomfortable"),
    "Impacts & Collisions": ("impact", "collision", "crash", "thud", "slam"),
    "Footsteps & Movement Sounds": ("footsteps", "walking", "running", "gravel", "pavement"),
    "Environmental & Ambient": ("rain", "wind", "thunderstorm", "fire", "ambient"),
    "Cooking & Kitchen Sounds": ("cooking", "kitchen", "sizzle", "chopping", "boiling"),
    "Mechanical & Tool Sounds": ("engine", "gear", "tool", "mechanical", "typewriter"),
    "ASMR & Ambient": ("asmr", "tapping", "scratching", "brushing", "crinkling"),
    "Organic & Nature Sounds": ("nature", "leaves", "ice cracking", "water dripping", "buzzing"),
    "Explicit Audio Description": ("audio layers", "sound sources", "audio description", "synchronized sound"),
    "Martial Arts & Fighting": ("boxing", "mma", "wrestling", "sparring", "martial arts"),
    "Extreme & Action Sports": ("skateboarding", "surfing", "bmx", "parkour", "stunt"),
    "Vehicle Chases & Racing": ("car chase", "motorcycle", "racing", "drifting", "speed"),
    "Sports Gameplay": ("slam dunk", "goal", "home run", "touchdown", "sports action"),
    "Energetic Dance & Choreography": ("dance", "choreography", "breakdancing", "routine", "flash mob"),
    "Combat Sports": ("boxing", "mma", "wrestling", "fencing", "judo"),
    "Racing & Speed": ("auto racing", "horse racing", "cycling", "sprint", "finish line"),
    "Water Sports": ("swimming", "diving", "water polo", "kayaking", "sailing"),
    "Gymnastics & Acrobatics": ("gymnastics", "vault", "beam", "acrobatics", "trampoline"),
    "Track & Field": ("track", "sprinting", "hurdles", "pole vault", "javelin"),
    "Winter & Ice Sports": ("figure skating", "skiing", "curling", "speed skating", "ski jump"),
    "Racket & Individual Sports": ("badminton", "tennis", "archery", "rowing", "weightlifting", "climbing"),
    "Team & Field Sports": ("cricket", "rugby", "lacrosse", "handball", "field hockey"),
    "Joy, Love & Infatuation": ("love", "romance", "romantic", "smile", "happy", "affection", "infatuation"),
    "Sadness, Crying & Grief": ("cry", "crying", "grief", "sad", "tears", "heartbreak", "mourning"),
    "Anger, Upset & Sarcasm": ("angry", "anger", "upset", "sarcasm", "argument", "frustration", "rage"),
    "Excitement & Emotional Release": ("excited", "celebration", "surprise", "laugh", "joy", "release", "cheer"),
    "Realization & Emotional Turns": ("realization", "realisation", "reveal", "pause", "shock", "understanding", "transition"),
    "Breakdowns & Mixed Transitions": ("breakdown", "meltdown", "bittersweet", "conflicted", "mixed emotions", "crying", "emotional"),
    "Swimming & Underwater Angles": ("swimming", "swim", "freestyle", "relay", "underwater", "flip turn", "dive"),
    "Gymnastics & Acrobatics": ("gymnastics", "vault", "beam", "floor", "landing", "trampoline", "acrobatics"),
    "Running, Track & Field": ("track", "running", "sprint", "hurdles", "relay", "finish line", "javelin"),
    "Skating & Winter Sports": ("skating", "skiing", "snowboard", "winter", "ice", "speed skating", "ski jump"),
    "Precision & Equipment Sports": ("archery", "rowing", "weightlifting", "climbing", "tennis", "badminton", "golf"),
    "Team, Contact & Stadium Sports": ("football", "basketball", "rugby", "cricket", "hockey", "stadium", "goal"),
}

CINEMATIC_CONTEXT_TERMS = (
    "movie", "film", "scene", "cinematic", "acting", "performance", "character", "dialogue", "drama", "romance",
)

CINEMATIC_EMOTION_TERMS = (
    "emotion", "emotional", "cry", "crying", "sad", "happy", "love", "angry", "upset", "tears",
    "breakdown", "realization", "realisation", "romantic", "heartbreak", "smile", "sarcasm",
)

SPORTS_CONTEXT_TERMS = (
    "sport", "sports", "athlete", "match", "game", "race", "tournament", "championship", "olympic",
    "swimming", "runner", "track", "gymnastics", "skating", "skiing", "archery", "rowing",
    "football", "basketball", "rugby", "cricket", "hockey", "tennis", "broadcast", "replay",
)

CINEMATIC_BLOCKED_TERMS = (
    "vlog", "podcast", "interview", "prank", "challenge", "gameplay", "sports", "news panel",
)

SPORTS_BLOCKED_TERMS = (
    "movie", "film", "scene", "dialogue", "podcast", "vlog", "prank", "challenge",
)

DISCOVERY_QUERY_FALLBACKS = {
    "AV_SYNC_SOUND_EFFECTS": [
        "authentic audio 1080p",
        "ambient sound 1080p",
        "natural sound no music 1080p",
        "real world foley 1080p",
    ],
    "MULTI_SPEAKER_DIALOGUE": [
        "natural conversation 1080p",
        "real people talking 1080p",
        "unscripted dialogue 1080p",
        "candid interview 1080p",
    ],
    "HIGH_MOTION_ACTION": [
        "wide shot raw footage 1080p",
        "practice session 1080p",
        "ambient crowd audio 1080p",
        "full scene 1080p",
    ],
    "PERSON_EMOTING": [
        "genuine reaction 1080p",
        "candid emotion 1080p",
        "real person reaction 1080p",
        "authentic expression 1080p",
    ],
    CINEMATIC_EMOTION_CATEGORY: [
        "hollywood emotional acting 1080p",
        "cinematic close up reaction 1080p",
        "subtle emotional transition 1080p",
        "realistic movie scene 1080p",
    ],
    IMMERSIVE_SPORTS_CATEGORY: [
        "professional sports broadcast 1080p",
        "immersive sports replay 1080p",
        "natural sports audio 1080p",
        "slow motion wow moment 1080p",
    ],
}

CATEGORY_HINTS: dict[str, dict[str, list[str]]] = {
    "AV_SYNC_SOUND_EFFECTS": {
        "positive": ["no music", "real sound", "natural audio", "foley", "ambient"],
        "negative": ["-music", "-remix", "-song", "-cover", "-lyrics", "-royalty free", "-free download"],
    },
    "MULTI_SPEAKER_DIALOGUE": {
        "positive": ["real conversation", "natural dialogue", "interview", "podcast"],
        "negative": ["-music", "-song", "-asmr", "-roleplay", "-scripted", "-gaming", "-walkthrough", "-playthrough", "-dub"],
    },
    "HIGH_MOTION_ACTION": {
        "positive": ["raw footage", "no commentary", "practice", "training", "amateur", "full body"],
        "negative": ["-commentary", "-reaction", "-music", "-official", "-broadcast", "-highlights", "-gaming", "-walkthrough", "-podcast"],
    },
    "PERSON_EMOTING": {
        "positive": ["real reaction", "genuine emotion", "candid", "vlog"],
        "negative": ["-music", "-song", "-acting", "-scene", "-movie", "-stock footage", "-royalty free", "-greenscreen"],
    },
    CINEMATIC_EMOTION_CATEGORY: {
        "positive": ["hollywood movie scene", "cinematic acting", "subtle emotional transition", "close up reaction"],
        "negative": [
            "-vlog", "-podcast", "-interview", "-prank", "-challenge", "-explained", "-recap",
            "-meme", "-status", "-whatsapp", "-vertical", "-subtitles", "-dubbed",
        ],
    },
    IMMERSIVE_SPORTS_CATEGORY: {
        "positive": ["professional broadcast", "immersive sports angle", "natural sports audio", "slow motion replay"],
        "negative": [
            "-movie", "-film", "-scene", "-podcast", "-interview", "-mobile", "-vertical",
            "-fan", "-cam", "-meme", "-training", "-vlog",
        ],
    },
}


@dataclass
class Hints:
    positive: list[str]
    negative: list[str]


def _keyword_excerpt(text: str, *, limit: int = 8) -> str:
    tokens = re.findall(r"[A-Za-z0-9']+", text.lower())
    picked: list[str] = []
    for token in tokens:
        if len(token) < 3 or token in DESCRIPTION_STOPWORDS:
            continue
        if token in picked:
            continue
        picked.append(token)
        if len(picked) >= limit:
            break
    return " ".join(picked)


def _contains_term(blob: str, term: str) -> bool:
    parts = [re.escape(part) for part in term.lower().split() if part]
    if not parts:
        return False
    pattern = r"\b" + r"\s+".join(parts) + r"\b"
    return re.search(pattern, blob, re.IGNORECASE) is not None


def _clean_label_phrase(text: str) -> str:
    text = text.replace("&", " and ")
    text = re.sub(r"[-/]+", " ", text)
    text = re.sub(r"[^A-Za-z0-9\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _keyword_terms(text: str, *, limit: int = 10) -> list[str]:
    return [
        term
        for term in _keyword_excerpt(text, limit=limit).split()
        if term and term not in GENERIC_LABEL_STOPWORDS
    ]


def _score_term_hits(title_blob: str, aux_blob: str, terms: Iterable[str]) -> int:
    score = 0
    seen: set[str] = set()
    for term in terms:
        normalized = term.strip().lower()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        if _contains_term(title_blob, normalized):
            score += 3
        elif _contains_term(aux_blob, normalized):
            score += 1
    return score


def _hints_for(category: str, subcategory: str) -> Hints:
    """Return positive + negative search hints for the given (sub)category."""
    base = CATEGORY_HINTS.get(category, {})
    positive = list(base.get("positive", []))
    negative = list(base.get("negative", []))

    if subcategory in SPORTS_SUBCATEGORIES:
        positive += ["raw footage", "no commentary", "ambient sound only"]
        negative += ["-commentary", "-highlights", "-broadcast", "-official", "-music"]
    if category == CINEMATIC_EMOTION_CATEGORY:
        positive += SUBCATEGORY_QUERY_ALIASES.get(subcategory, [])[:2]
        negative += ["-reaction mashup", "-fan edit", "-tribute", "-compilation", "-capcut"]
    if category == IMMERSIVE_SPORTS_CATEGORY:
        positive += ["clean stadium audio", "broadcast replay", "wow moment"]
        positive += SUBCATEGORY_QUERY_ALIASES.get(subcategory, [])[:2]
        negative += ["-commentary compilation", "-highlight reel", "-phone footage"]

    universal = list(UNIVERSAL_NEGATIVES)
    if category == "PERSON_EMOTING":
        universal = [t for t in universal if t not in {"-reaction", "-reaction"}]
    if category in {"HIGH_MOTION_ACTION", "MULTI_SPEAKER_DIALOGUE"}:
        universal = [t for t in universal if t not in {"-reaction"}]

    return Hints(
        positive=list(dict.fromkeys(positive)),
        negative=list(dict.fromkeys(negative + universal)),
    )


def requires_animation(description: str = "", subcategory: str = "") -> bool:
    """Only allow animated footage when the requirement explicitly asks for it."""
    blob = f"{subcategory} {description}".lower()
    return any(keyword in blob for keyword in ANIMATION_KEYWORDS)


def risk_term_allowlist(category: str = "", subcategory: str = "", description: str = "") -> set[str]:
    allowed: set[str] = set()
    if requires_animation(description, subcategory):
        allowed.update({"animation", "animated", "anime", "cartoon", "cgi"})
    if category == CINEMATIC_EMOTION_CATEGORY:
        allowed.update({"scene", "movie", "film"})
    if category == IMMERSIVE_SPORTS_CATEGORY:
        allowed.update({"broadcast", "official"})
    return allowed


def score_text_relevance(
    category: str,
    subcategory: str,
    requirement: str,
    title: str,
    channel: str = "",
    description: str = "",
) -> int:
    title_blob = (title or "").lower()
    aux_blob = " ".join(filter(None, [channel or "", description or ""])).lower()

    terms: list[str] = []
    terms.extend(SUBCATEGORY_RELEVANCE_TERMS.get(subcategory, ()))
    terms.extend(_keyword_terms(subcategory, limit=6))
    terms.extend(_keyword_terms(requirement, limit=10))

    if category == "AV_SYNC_SOUND_EFFECTS":
        terms.extend(SOUND_CONTEXT_TERMS)
    elif category == "MULTI_SPEAKER_DIALOGUE":
        terms.extend(SPEECH_TERMS)
    elif category == "HIGH_MOTION_ACTION":
        terms.extend(ACTION_CONTEXT_TERMS)
    elif category == "PERSON_EMOTING":
        terms.extend(EMOTION_TERMS)
    elif category == CINEMATIC_EMOTION_CATEGORY:
        terms.extend(CINEMATIC_CONTEXT_TERMS)
        terms.extend(CINEMATIC_EMOTION_TERMS)
    elif category == IMMERSIVE_SPORTS_CATEGORY:
        terms.extend(SPORTS_CONTEXT_TERMS)

    return _score_term_hits(title_blob, aux_blob, terms)


def is_text_relevant(
    category: str,
    subcategory: str,
    requirement: str,
    title: str,
    channel: str = "",
    description: str = "",
    *,
    strict: bool = False,
) -> tuple[bool, str]:
    """Category-fit check after the risk filter.

    When ``strict=False`` (default, used for flat search results that have no
    description), required-group matching is applied to the title only and the
    minimum relevance score is halved.  ``strict=True`` is used post-metadata-
    enrichment when we have the full description + tags available.
    """
    title_blob = (title or "").lower()
    aux_blob = " ".join(filter(None, [channel or "", description or ""])).lower()
    full_blob = f"{title_blob} {aux_blob}".strip()
    if not full_blob:
        return False, "missing candidate text"

    if category == CINEMATIC_EMOTION_CATEGORY:
        blocked = CINEMATIC_BLOCKED_TERMS
        required_groups: tuple = (
            CINEMATIC_CONTEXT_TERMS,
            tuple(dict.fromkeys(CINEMATIC_EMOTION_TERMS + SUBCATEGORY_RELEVANCE_TERMS.get(subcategory, ()))),
        )
    elif category == IMMERSIVE_SPORTS_CATEGORY:
        blocked = SPORTS_BLOCKED_TERMS
        required_groups = (
            tuple(dict.fromkeys(SPORTS_CONTEXT_TERMS + SUBCATEGORY_RELEVANCE_TERMS.get(subcategory, ()))),
        )
    elif subcategory in SUBCATEGORY_REQUIRED_GROUPS:
        blocked = CATEGORY_BLOCKED_TERMS.get(category, ())
        required_groups = SUBCATEGORY_REQUIRED_GROUPS[subcategory]
    elif category == "AV_SYNC_SOUND_EFFECTS":
        blocked = CATEGORY_BLOCKED_TERMS.get(category, ())
        required_groups = (SOUND_CONTEXT_TERMS,)
    elif category == "MULTI_SPEAKER_DIALOGUE":
        blocked = CATEGORY_BLOCKED_TERMS.get(category, ())
        required_groups = (SPEECH_TERMS,)
    elif category == "HIGH_MOTION_ACTION":
        blocked = CATEGORY_BLOCKED_TERMS.get(category, ())
        required_groups = (ACTION_CONTEXT_TERMS,)
    elif category == "PERSON_EMOTING":
        blocked = CATEGORY_BLOCKED_TERMS.get(category, ())
        required_groups = (EMOTION_TERMS, HUMAN_REACTION_TERMS)
    else:
        blocked = ()
        required_groups = ()

    for blocked_term in blocked:
        if _contains_term(full_blob, blocked_term):
            return False, blocked_term

    if strict:
        for group in required_groups:
            if not any(_contains_term(full_blob, term) for term in group):
                return False, "missing category-specific cues"
    else:
        any_group_matched = False
        for group in required_groups:
            if any(_contains_term(title_blob, term) or _contains_term(aux_blob, term) for term in group):
                any_group_matched = True
                break
        if required_groups and not any_group_matched:
            return False, "missing category-specific cues"

    min_score = CATEGORY_MIN_RELEVANCE_SCORE.get(category, 3)
    if not strict:
        min_score = max(1, min_score // 2)
    score = score_text_relevance(category, subcategory, requirement, title, channel, description)
    if score < min_score:
        return False, f"low relevance score ({score})"
    return True, ""


# ---------------------------------------------------------------------------
# Query expansion
# ---------------------------------------------------------------------------
def query_variants(category: str, subcategory: str, description: str,
                   *, limit: int = 4) -> list[str]:
    """Build clean, short YouTube search queries for the given (cat, sub) pair.

    IMPORTANT: YouTube search (via yt-dlp ytsearch) does NOT honour the
    `-term` negative operator — embedding negatives produces zero results.
    Negative filtering is handled in the post-search pipeline via
    `query_negative_terms()` + `is_text_risky()`.  This function therefore
    returns ONLY positive query strings, each 4-8 words long.
    """
    sub_clean = _clean_label_phrase(subcategory)
    short_desc = _keyword_excerpt(description, limit=5).replace("—", " ").replace("–", " ").replace(",", "")
    desc_only = _clean_label_phrase(short_desc)
    allow_animated = requires_animation(description, subcategory)

    seeds: list[str] = []

    alias_subjects = [_clean_label_phrase(a) for a in SUBCATEGORY_QUERY_ALIASES.get(subcategory, []) if a]
    for alias in alias_subjects[:3]:
        seeds.append(f"{alias} 1080p")

    if allow_animated:
        seeds.append(f"{sub_clean} animated cartoon 1080p")
        seeds.append(f"animated {desc_only or sub_clean} 1080p")
    elif category == CINEMATIC_EMOTION_CATEGORY:
        seeds.append(f"{sub_clean} movie scene 1080p")
        seeds.append(f"{sub_clean} cinematic acting close up 1080p")
        if desc_only:
            seeds.append(f"{desc_only} cinematic close up 1080p")
    elif category == IMMERSIVE_SPORTS_CATEGORY:
        seeds.append(f"{sub_clean} sports broadcast replay 1080p")
        seeds.append(f"{sub_clean} slow motion sports 1080p")
        if desc_only:
            seeds.append(f"{desc_only} professional sports 1080p")
    elif subcategory in SPORTS_SUBCATEGORIES:
        if desc_only:
            seeds.append(f"{desc_only} raw footage 1080p")
            seeds.append(f"{desc_only} slow motion 1080p")
        seeds.append(f"{sub_clean} raw footage 1080p")
        seeds.append(f"{sub_clean} training footage 1080p")
    elif category == "PERSON_EMOTING":
        if desc_only:
            seeds.append(f"{desc_only} reaction genuine 1080p")
        seeds.append(f"{sub_clean} genuine reaction 1080p")
        seeds.append(f"{sub_clean} real person emotion 1080p")
    elif category == "MULTI_SPEAKER_DIALOGUE":
        if desc_only:
            seeds.append(f"{desc_only} natural conversation 1080p")
        seeds.append(f"{sub_clean} candid conversation 1080p")
        seeds.append(f"{sub_clean} people talking 1080p")
    elif category == "AV_SYNC_SOUND_EFFECTS":
        if desc_only:
            seeds.append(f"{desc_only} sound video 1080p")
        seeds.append(f"{sub_clean} real sound footage 1080p")
        seeds.append(f"{sub_clean} audio sync video 1080p")
    else:
        if desc_only:
            seeds.append(f"{desc_only} 1080p")
        seeds.append(f"{sub_clean} real footage 1080p")
        seeds.append(f"{sub_clean} candid video 1080p")

    hints = _hints_for(category, subcategory)
    for hint in hints.positive[:2]:
        seeds.append(f"{sub_clean} {hint} 1080p")

    for suffix in DISCOVERY_QUERY_FALLBACKS.get(category, []):
        seeds.append(f"{sub_clean} {suffix}".strip())

    seen: set[str] = set()
    out: list[str] = []
    for q in seeds:
        q = re.sub(r"\s+", " ", q).strip()
        if not q or q in seen:
            continue
        seen.add(q)
        out.append(q)
        if len(out) >= limit:
            break
    return out


def query_negative_terms(category: str, subcategory: str, description: str) -> list[str]:
    """Return the list of negative search hint strings for post-search filtering.

    These are intentionally NOT embedded in the YouTube query string (see
    `query_variants`) but are used by the cron pipeline to reject titles /
    channels that contain obvious spam signals.
    """
    hints = _hints_for(category, subcategory)
    allow_animated = requires_animation(description, subcategory)
    allowed_risk_terms = risk_term_allowlist(category, subcategory, description)
    terms = list(hints.negative)
    if allow_animated:
        terms = [t for t in terms if t not in {"-animation", "-animated", "-anime", "-cartoon", "-cgi"}]
    if {"movie", "film", "scene"} & allowed_risk_terms:
        terms = [t for t in terms if t not in {"-scene", "-movie", "-film"}]
    if {"broadcast", "official"} & allowed_risk_terms:
        terms = [t for t in terms if t not in {"-broadcast", "-official"}]
    return [t.lstrip("-") for t in terms if t.startswith("-")]


# ---------------------------------------------------------------------------
# Text-risk patterns
# ---------------------------------------------------------------------------
# These are matched against title + channel + description (lower-cased).
# We use word-boundary regex so partial hits inside other words don't fire.
_RISK_TERMS = [
    r"\bshorts?\b",
    r"\btrailer\b",
    r"\bteaser\b",
    r"\bpromo\b",
    r"\bgopro\b",
    r"\bonboard\b",
    r"\bdashcam\b",
    r"\bmontage\b",
    r"\bcompilation\b",
    r"\btop\s*\d+\b",
    r"\bbest\s*of\b",
    r"\btutorial\b",
    r"\bhow[\s-]to\b",
    r"\blesson\b",
    r"\bmirrored\b",
    r"\bwalkthrough\b",
    r"\bplaythrough\b",
    r"\blivestream\b",
    r"\bmusic\s+video\b",
    r"\bdance\s+cover\b",
    r"\bfull\s+performance\b",
    r"\blyrics?\b",
    r"\banimation\b",
    r"\banimated\b",
    r"\banime\b",
    r"\bcartoon\b",
    r"\bcgi\b",
]
_RISK_RE = re.compile("|".join(_RISK_TERMS), re.IGNORECASE)


def is_text_risky(
    title: str,
    channel: str = "",
    description: str = "",
    *,
    allow_animated: bool = False,
    allowed_terms: Iterable[str] | None = None,
) -> tuple[bool, str]:
    """Return (risky, matched_term).  ``risky=True`` means reject."""
    blob = " ".join(filter(None, [title or "", channel or "", description or ""]))
    allow_terms = {term.lower() for term in (allowed_terms or ())}
    m = _RISK_RE.search(blob)
    if m:
        matched = m.group(0).lower()
        if allow_animated and matched in {"animation", "animated", "anime", "cartoon", "cgi"}:
            return False, ""
        if matched in allow_terms:
            return False, ""
        return True, matched
    return False, ""


# ---------------------------------------------------------------------------
# Technical assessment
# ---------------------------------------------------------------------------
TARGET_WIDTH_RANGE = range(1900, 1931)
TARGET_HEIGHT_RANGE = range(1070, 1091)
ALLOWED_FPS = {24, 25, 30, 50, 60}  # 50 included for PAL broadcast sources
ALLOWED_ASR = {48000}               # 48 kHz is MANDATORY for all submissions
MIN_DURATION_S = 30                 # long-form gate (anything shorter is usually a clip/short)
ALLOWED_ASPECT = (16, 9)


def _round_fps(value: float | int | None) -> int:
    try:
        return int(round(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _aspect_ok(width: int, height: int) -> bool:
    if not width or not height:
        return False
    # 16:9 with a small tolerance — many real streams come back as 1920x1088 etc.
    ratio = width / height
    target = ALLOWED_ASPECT[0] / ALLOWED_ASPECT[1]
    return abs(ratio - target) <= 0.03


def _is_1080p_target(width: int, height: int) -> bool:
    return width in TARGET_WIDTH_RANGE and height in TARGET_HEIGHT_RANGE


def _has_audio(meta: dict) -> bool:
    if not meta:
        return False

    top_level_codec = str(meta.get("acodec") or "").lower()
    if top_level_codec and top_level_codec != "none":
        return True

    if int(meta.get("audio_channels") or 0) > 0:
        return True

    if int(meta.get("asr") or 0) > 0:
        return True

    for fmt in meta.get("formats") or []:
        codec = str(fmt.get("acodec") or "").lower()
        if codec and codec != "none":
            return True
    return False


def normalize_media_metadata(meta: dict) -> dict:
    """Fill missing top-level media fields from the best matching format."""
    normalized = dict(meta or {})
    best = pick_best_format(normalized.get("formats") or [])
    if not best:
        return normalized

    for field in ("width", "height", "fps", "asr", "acodec", "audio_channels", "thumbnail"):
        if not normalized.get(field) and best.get(field):
            normalized[field] = best.get(field)

    if not normalized.get("webpage_url") and normalized.get("original_url"):
        normalized["webpage_url"] = normalized["original_url"]

    return normalized


def assess_video(meta: dict) -> tuple[bool, str]:
    """Validate a yt-dlp metadata dict against our hard technical rules.

    Returns ``(passed, reason)``.  ``reason`` is empty when ``passed=True``.
    """
    if not meta:
        return False, "empty metadata"
    meta = normalize_media_metadata(meta)

    if meta.get("is_live") or meta.get("was_live"):
        return False, "live stream"

    url = (meta.get("webpage_url") or meta.get("original_url") or "")
    if "/shorts/" in url.lower():
        return False, "shorts url"

    duration = int(meta.get("duration") or 0)
    if duration < MIN_DURATION_S:
        return False, f"too short ({duration}s)"

    width = int(meta.get("width") or 0)
    height = int(meta.get("height") or 0)
    if not _is_1080p_target(width, height):
        return False, f"resolution {width}x{height} is not 1080p-class"

    if not _aspect_ok(width, height):
        return False, "non-16:9 aspect"

    fps = _round_fps(meta.get("fps"))
    if fps not in ALLOWED_FPS:
        return False, f"fps {fps} not in {sorted(ALLOWED_FPS)}"

    if not _has_audio(meta):
        return False, "no audio track detected"

    asr = int(meta.get("asr") or 0)
    if asr != 0 and asr not in ALLOWED_ASR:
        return False, f"audio sample rate {asr} not in {sorted(ALLOWED_ASR)}"

    return True, ""


# ---------------------------------------------------------------------------
# Format picking — used as a tie-breaker when yt-dlp gives multiple formats.
# ---------------------------------------------------------------------------
def pick_best_format(formats: Iterable[dict]) -> dict | None:
    """Choose the highest-quality format that matches our allowed grid.

    Preference order:
      1. 1080p-class @ 30/60 fps with 48 kHz audio
      2. 1080p-class @ any allowed fps
    """
    best = None
    best_score = -1
    for f in formats or []:
        w = int(f.get("width") or 0)
        h = int(f.get("height") or 0)
        fps = _round_fps(f.get("fps"))
        asr = int(f.get("asr") or 0)
        if not _is_1080p_target(w, h) or fps not in ALLOWED_FPS:
            continue
        score = 0
        score += 100 if (w, h) == (1920, 1080) else 80
        score += 20 if fps in (30, 60) else 10
        score += 10 if asr == 48000 else 0
        if score > best_score:
            best_score = score
            best = f
    return best
