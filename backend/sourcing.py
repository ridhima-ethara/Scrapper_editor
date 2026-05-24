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

# Subcategory groups that share the same intent profile
SPORTS_SUBCATEGORIES = {
    "Sports Gameplay", "Combat Sports", "Racing & Speed", "Water Sports",
    "Gymnastics & Acrobatics", "Track & Field", "Winter & Ice Sports",
    "Racket & Individual Sports", "Team & Field Sports",
    "Martial Arts & Fighting", "Extreme & Action Sports",
}

ANIMATED_SUBCATEGORIES = {
    "Object & Character Speech",
}

ANIMATION_KEYWORDS = (
    "animate", "animated", "animation", "anime", "cartoon", "cgi", "pixar", "3d render",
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
}


@dataclass
class Hints:
    positive: list[str]
    negative: list[str]


def _hints_for(category: str, subcategory: str) -> Hints:
    """Return positive + negative search hints for the given (sub)category."""
    base = CATEGORY_HINTS.get(category, {})
    positive = list(base.get("positive", []))
    negative = list(base.get("negative", []))

    if subcategory in SPORTS_SUBCATEGORIES:
        # Sports footage we want is RAW: no commentary, no broadcast overlay.
        positive += ["raw footage", "no commentary", "ambient sound only"]
        negative += ["-commentary", "-highlights", "-broadcast", "-official", "-music"]
    # de-duplicate while preserving order
    return Hints(
        positive=list(dict.fromkeys(positive)),
        negative=list(dict.fromkeys(negative + UNIVERSAL_NEGATIVES)),
    )


def requires_animation(description: str = "", subcategory: str = "") -> bool:
    """Only allow animated footage when the requirement explicitly asks for it."""
    blob = f"{subcategory} {description}".lower()
    return any(keyword in blob for keyword in ANIMATION_KEYWORDS)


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
    desc_words = [w for w in re.split(r"\s+", description or "") if w]
    short_desc = " ".join(desc_words[:5]).replace("—", " ").replace("–", " ").replace(",", "")

    hints = _hints_for(category, subcategory)
    allow_animated = requires_animation(description, subcategory)
    negative_terms = list(hints.negative)
    if allow_animated:
        negative_terms = [term for term in negative_terms if term not in {
            "-animation", "-animated", "-anime", "-cartoon", "-cgi",
        }]
    negatives_tail = " ".join(negative_terms)

    seeds: list[str] = []
    if allow_animated:
        seeds.append(f"{sub_clean} animation cartoon 1080p")
        seeds.append(f"animated {short_desc} 1080p")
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

    desc_excerpt = " ".join(desc_words[:8]).replace("—", " ").replace("–", " ").replace(",", "")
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


def is_text_risky(title: str, channel: str = "", description: str = "", *, allow_animated: bool = False) -> tuple[bool, str]:
    """Return (risky, matched_term).  ``risky=True`` means reject."""
    blob = " ".join(filter(None, [title or "", channel or "", description or ""]))
    m = _RISK_RE.search(blob)
    if m:
        if allow_animated and m.group(0).lower() in {"animation", "animated", "anime", "cartoon", "cgi"}:
            return False, ""
        return True, m.group(0).lower()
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
