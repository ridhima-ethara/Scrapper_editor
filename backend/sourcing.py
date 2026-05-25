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
    "-reaction",
    "-lyrics",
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
        "negative": ["-music", "-remix", "-song", "-cover", "-lyrics"],
    },
    "MULTI_SPEAKER_DIALOGUE": {
        "positive": ["real conversation", "natural dialogue", "interview", "podcast"],
        "negative": ["-music", "-song", "-asmr", "-roleplay", "-scripted"],
    },
    "HIGH_MOTION_ACTION": {
        "positive": ["raw footage", "no commentary", "practice", "training", "amateur", "full body"],
        "negative": ["-commentary", "-reaction", "-music", "-official", "-broadcast", "-highlights"],
    },
    "PERSON_EMOTING": {
        "positive": ["real reaction", "genuine emotion", "candid", "vlog"],
        "negative": ["-music", "-song", "-acting", "-scene", "-movie"],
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


def _hints_for(category: str, subcategory: str) -> Hints:
    """Return positive + negative search hints for the given (sub)category."""
    base = CATEGORY_HINTS.get(category, {})
    positive = list(base.get("positive", []))
    negative = list(base.get("negative", []))

    if subcategory in SPORTS_SUBCATEGORIES:
        # Sports footage we want is RAW: no commentary, no broadcast overlay.
        positive += ["raw footage", "no commentary", "ambient sound only"]
        negative += ["-commentary", "-highlights", "-broadcast", "-official", "-music"]
    if category == CINEMATIC_EMOTION_CATEGORY:
        positive += SUBCATEGORY_QUERY_ALIASES.get(subcategory, [])[:2]
        negative += ["-reaction mashup", "-fan edit", "-tribute", "-compilation", "-capcut"]
    if category == IMMERSIVE_SPORTS_CATEGORY:
        positive += ["clean stadium audio", "broadcast replay", "wow moment"]
        positive += SUBCATEGORY_QUERY_ALIASES.get(subcategory, [])[:2]
        negative += ["-commentary compilation", "-highlight reel", "-phone footage"]
    # de-duplicate while preserving order
    return Hints(
        positive=list(dict.fromkeys(positive)),
        negative=list(dict.fromkeys(negative + UNIVERSAL_NEGATIVES)),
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


def is_text_relevant(
    category: str,
    subcategory: str,
    requirement: str,
    title: str,
    channel: str = "",
    description: str = "",
) -> tuple[bool, str]:
    """Cheap category-fit check after the risk filter.

    The default pipeline already strips out obvious bad formats. This extra
    pass is only strict for categories that need clearer intent separation.
    """
    blob = " ".join(filter(None, [title or "", channel or "", description or "", requirement or ""])).lower()

    if category == CINEMATIC_EMOTION_CATEGORY:
        blocked = CINEMATIC_BLOCKED_TERMS
        required_groups = (
            CINEMATIC_CONTEXT_TERMS,
            tuple(dict.fromkeys(CINEMATIC_EMOTION_TERMS + SUBCATEGORY_RELEVANCE_TERMS.get(subcategory, ()))),
        )
    elif category == IMMERSIVE_SPORTS_CATEGORY:
        blocked = SPORTS_BLOCKED_TERMS
        required_groups = (
            tuple(dict.fromkeys(SPORTS_CONTEXT_TERMS + SUBCATEGORY_RELEVANCE_TERMS.get(subcategory, ()))),
        )
    else:
        return True, ""

    for blocked_term in blocked:
        if _contains_term(blob, blocked_term):
            return False, blocked_term

    for group in required_groups:
        if not any(_contains_term(blob, term) for term in group):
            return False, "missing category-specific cues"
    return True, ""


# ---------------------------------------------------------------------------
# Query expansion
# ---------------------------------------------------------------------------
def query_variants(category: str, subcategory: str, description: str,
                   *, limit: int = 4) -> list[str]:
    """Build a small set of focused search queries for a (cat, sub) pair.

    The queries combine the subcategory, a short description excerpt, one
    positive hint per variant, and a fixed tail of negatives so the user gets
    fewer compilations / promos / shorts in their candidate list.
    """
    sub_clean = subcategory.replace("&", "and").strip()
    short_desc = _keyword_excerpt(description, limit=6).replace("—", " ").replace("–", " ").replace(",", "")

    hints = _hints_for(category, subcategory)
    allow_animated = requires_animation(description, subcategory)
    allowed_risk_terms = risk_term_allowlist(category, subcategory, description)
    negative_terms = list(hints.negative)
    if allow_animated:
        negative_terms = [term for term in negative_terms if term not in {
            "-animation", "-animated", "-anime", "-cartoon", "-cgi",
        }]
    if {"movie", "film", "scene"} & allowed_risk_terms:
        negative_terms = [term for term in negative_terms if term not in {"-scene", "-movie", "-film"}]
    if {"broadcast", "official"} & allowed_risk_terms:
        negative_terms = [term for term in negative_terms if term not in {"-broadcast", "-official"}]
    negatives_tail = " ".join(negative_terms)

    seeds: list[str] = []
    if allow_animated:
        seeds.append(f"{sub_clean} animation cartoon 1080p")
        seeds.append(f"animated {short_desc} 1080p")
    elif category == CINEMATIC_EMOTION_CATEGORY:
        seeds.append(f"{sub_clean} hollywood movie scene 1080p")
        seeds.append(f"{sub_clean} cinematic acting close up 1080p")
        seeds.append(f"{sub_clean} subtle emotional transition 1080p")
    elif category == IMMERSIVE_SPORTS_CATEGORY:
        seeds.append(f"{sub_clean} professional sports broadcast 1080p")
        seeds.append(f"{sub_clean} immersive sports replay 1080p")
        seeds.append(f"{sub_clean} natural sports audio 1080p")
    elif subcategory in SPORTS_SUBCATEGORIES:
        seeds.append(f"{sub_clean} raw footage 1080p")
        seeds.append(f"{sub_clean} pure gameplay 1080p")
        seeds.append(f"{sub_clean} stadium atmosphere 1080p")
    else:
        seeds.append(f"{sub_clean} {short_desc} 1080p".strip())
        seeds.append(f"{sub_clean} real footage 1080p")

    # Append one variant per positive hint so each query has a distinct angle.
    for hint in hints.positive:
        seeds.append(f"{sub_clean} {hint} 1080p")

    desc_excerpt = _keyword_excerpt(description, limit=10).replace("—", " ").replace("–", " ").replace(",", "")
    if desc_excerpt:
        seeds.append(f"{sub_clean} {desc_excerpt} raw footage 1080p".strip())
        seeds.append(f"{desc_excerpt} authentic audio 1080p".strip())

    for suffix in DISCOVERY_QUERY_FALLBACKS.get(category, []):
        seeds.append(f"{sub_clean} {suffix}".strip())

    if allow_animated:
        seeds.extend([
            f"{sub_clean} anime scene 1080p",
            f"{sub_clean} CGI cinematic 1080p",
        ])
    elif category == CINEMATIC_EMOTION_CATEGORY:
        seeds.extend([
            f"{sub_clean} emotional acting scene 1080p",
            f"{sub_clean} realistic movie reaction 1080p",
            f"{sub_clean} close up character moment 1080p",
        ])
    elif category == IMMERSIVE_SPORTS_CATEGORY:
        seeds.extend([
            f"{sub_clean} slow motion sports replay 1080p",
            f"{sub_clean} broadcast wow moment 1080p",
            f"{sub_clean} ambient stadium audio 1080p",
        ])
    elif subcategory in SPORTS_SUBCATEGORIES:
        seeds.extend([
            f"{sub_clean} training footage 1080p",
            f"{sub_clean} slow motion raw 1080p",
            f"{sub_clean} full sequence 1080p",
        ])
    else:
        seeds.extend([
            f"{sub_clean} candid footage 1080p",
            f"{sub_clean} unedited clip 1080p",
            f"{sub_clean} full scene 1080p",
        ])

    # De-duplicate while preserving order, attach negatives tail, then cap.
    seen: set[str] = set()
    out: list[str] = []
    for q in seeds:
        q = re.sub(r"\s+", " ", q).strip()
        full = f"{q} {negatives_tail}".strip()
        if full in seen:
            continue
        seen.add(full)
        out.append(full)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# Text-risk patterns
# ---------------------------------------------------------------------------
# These are matched against title + channel + description (lower-cased).
# We use word-boundary regex so partial hits inside other words don't fire.
_RISK_TERMS = [
    # short / promo formats
    r"\bshort(s)?\b", r"\btrailer\b", r"\bteaser\b", r"\bpromo\b",
    # camera-rig POV that we usually don't want unless explicitly desired
    r"\bpov\b", r"\bgopro\b", r"\bonboard\b", r"\bdashcam\b",
    # broadcast / official productions
    r"\bbroadcast\b", r"\blive\b", r"\bhighlights\b", r"\bofficial\b",
    # compilations
    r"\bmontage\b", r"\bcompilation\b", r"\btop\s*\d+\b", r"\bbest\s*of\b",
    # tutorials
    r"\btutorial\b", r"\bhow to\b", r"\blesson\b", r"\bmirrored\b",
    # music / performance
    r"\bmusic video\b", r"\bdance cover\b", r"\bfull performance\b", r"\blyrics?\b",
    # scripted / cinematic
    r"\bscene\b", r"\bmovie\b", r"\bfilm\b",
    # reaction content
    r"\breaction\b", r"\breview\b",
    # animated footage (disabled unless explicitly requested)
    r"\banimation\b", r"\banimated\b", r"\banime\b", r"\bcartoon\b", r"\bcgi\b",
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


def assess_video(meta: dict) -> tuple[bool, str]:
    """Validate a yt-dlp metadata dict against our hard technical rules.

    Returns ``(passed, reason)``.  ``reason`` is empty when ``passed=True``.
    """
    if not meta:
        return False, "empty metadata"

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
    if asr not in ALLOWED_ASR:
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
