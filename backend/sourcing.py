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
    if subcategory in ANIMATED_SUBCATEGORIES:
        positive += ["animation", "animated"]

    # de-duplicate while preserving order
    return Hints(
        positive=list(dict.fromkeys(positive)),
        negative=list(dict.fromkeys(negative + UNIVERSAL_NEGATIVES)),
    )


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
    negatives_tail = " ".join(hints.negative)

    seeds: list[str] = []
    if sub_clean in ANIMATED_SUBCATEGORIES:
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
    for hint in hints.positive[:3]:
        seeds.append(f"{sub_clean} {hint} 1080p")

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
]
_RISK_RE = re.compile("|".join(_RISK_TERMS), re.IGNORECASE)


def is_text_risky(title: str, channel: str = "", description: str = "") -> tuple[bool, str]:
    """Return (risky, matched_term).  ``risky=True`` means reject."""
    blob = " ".join(filter(None, [title or "", channel or "", description or ""]))
    m = _RISK_RE.search(blob)
    if m:
        return True, m.group(0).lower()
    return False, ""


# ---------------------------------------------------------------------------
# Technical assessment
# ---------------------------------------------------------------------------
ALLOWED_RESOLUTIONS = {(1920, 1080), (1280, 720)}
ALLOWED_FPS = {24, 25, 30, 50, 60}  # 50 included for PAL broadcast sources
ALLOWED_ASR = {44100, 48000}        # be lenient on 44.1k; many real recordings use it
MIN_DURATION_S = 30                 # long-form gate (anything shorter is usually a clip/short)
MAX_DURATION_S = 60 * 60 * 2        # 2h hard ceiling — avoid 8h streams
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
    if duration > MAX_DURATION_S:
        return False, f"too long ({duration}s)"

    width = int(meta.get("width") or 0)
    height = int(meta.get("height") or 0)
    if (width, height) not in ALLOWED_RESOLUTIONS:
        return False, f"resolution {width}x{height} not in allowed set"

    if not _aspect_ok(width, height):
        return False, "non-16:9 aspect"

    fps = _round_fps(meta.get("fps"))
    if fps not in ALLOWED_FPS:
        return False, f"fps {fps} not in {sorted(ALLOWED_FPS)}"

    asr = int(meta.get("asr") or 0)
    if asr and asr not in ALLOWED_ASR:
        return False, f"audio sample rate {asr} not in {sorted(ALLOWED_ASR)}"

    return True, ""


# ---------------------------------------------------------------------------
# Format picking — used as a tie-breaker when yt-dlp gives multiple formats.
# ---------------------------------------------------------------------------
def pick_best_format(formats: Iterable[dict]) -> dict | None:
    """Choose the highest-quality format that matches our allowed grid.

    Preference order:
      1. 1920x1080 @ 30/60 fps with 48 kHz audio
      2. 1920x1080 @ any allowed fps
      3. 1280x720  @ any allowed fps
    """
    best = None
    best_score = -1
    for f in formats or []:
        w = int(f.get("width") or 0)
        h = int(f.get("height") or 0)
        fps = _round_fps(f.get("fps"))
        asr = int(f.get("asr") or 0)
        if (w, h) not in ALLOWED_RESOLUTIONS or fps not in ALLOWED_FPS:
            continue
        score = 0
        score += 100 if (w, h) == (1920, 1080) else 50
        score += 20 if fps in (30, 60) else 10
        score += 10 if asr == 48000 else 0
        if score > best_score:
            best_score = score
            best = f
    return best
