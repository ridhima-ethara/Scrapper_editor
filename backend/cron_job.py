"""
Background Cron Job: 24/7 Video Discovery for all categories.

Pipeline (per category, per query):

    query_variants()  -> ytsearch flat results
                      -> dedupe vs seen_ids + DB
                      -> text-risk reject (cheap)
                      -> metadata enrichment via yt-dlp --dump-json (expensive)
                      -> technical assessment (hard rules)
                      -> insert into candidate_videos

The heavy lifting (heuristics + assessment) lives in ``sourcing.py`` so the
rules can be unit-tested and reused by the on-demand assignment flow.
"""
import asyncio
import json
import logging
from datetime import datetime, timezone

from drive_utils import get_cookies_path, resolve_bin
from sourcing import (
    assess_video,
    is_text_risky,
    is_text_relevant,
    query_variants,
    risk_term_allowlist,
    requires_animation,
)

logger = logging.getLogger(__name__)

# Per-cycle stats counters
_REJECT_REASONS = ("text_risk", "category_mismatch", "tech_fail", "enrich_fail", "duplicate")


class VideoCronJob:
    def __init__(self, db):
        self.db = db
        self.running = False
        self.task = None
        self.stats = {
            "started_at": None,
            "last_run": None,
            "current_category": None,
            "current_subcategory": None,
            "total_discovered": 0,
            "total_rejected": 0,
            "reject_breakdown": {r: 0 for r in _REJECT_REASONS},
            "cycle_count": 0,
            "errors": 0,
            "status": "stopped",
        }

    async def start(self):
        if self.running:
            return
        self.running = True
        self.stats["started_at"] = datetime.now(timezone.utc).isoformat()
        self.stats["status"] = "running"
        self.task = asyncio.create_task(self._run_loop())
        logger.info("Video cron job started")

    async def stop(self):
        self.running = False
        self.stats["status"] = "stopped"
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        logger.info("Video cron job stopped")

    def get_stats(self):
        return self.stats

    # ------------------------------------------------------------------ loop
    async def _run_loop(self):
        """Main loop: cycle through all categories continuously."""
        while self.running:
            try:
                categories = await self.db.categories.find({}, {"_id": 0}).to_list(200)
                if not categories:
                    logger.warning("No categories found, sleeping 60s...")
                    await asyncio.sleep(60)
                    continue

                self.stats["cycle_count"] += 1
                logger.info(
                    "Starting discovery cycle #%s for %s categories",
                    self.stats["cycle_count"], len(categories),
                )

                for cat in categories:
                    if not self.running:
                        break

                    category = cat["category"]
                    subcategory = cat["subcategory"]
                    description = cat.get("description", "")

                    self.stats["current_category"] = category
                    self.stats["current_subcategory"] = subcategory
                    self.stats["last_run"] = datetime.now(timezone.utc).isoformat()

                    try:
                        discovered = await self._discover_for(category, subcategory, description)
                        self.stats["total_discovered"] += discovered
                        if discovered:
                            logger.info(
                                "Cron: Discovered %s new videos for %s/%s",
                                discovered, category, subcategory,
                            )
                    except Exception as e:
                        self.stats["errors"] += 1
                        logger.error("Cron error for %s/%s: %s", category, subcategory, e)

                    # Delay between categories (2 minutes)
                    await asyncio.sleep(120)

                logger.info(
                    "Cycle #%s complete. Total discovered: %s | rejected: %s",
                    self.stats["cycle_count"],
                    self.stats["total_discovered"],
                    self.stats["total_rejected"],
                )
                await asyncio.sleep(300)

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.stats["errors"] += 1
                logger.error("Cron loop error: %s", e)
                await asyncio.sleep(60)

    # ---------------------------------------------------------------- pipeline
    async def _discover_for(self, category: str, subcategory: str, description: str) -> int:
        """Run the full sourcing pipeline for one (cat, sub) pair."""
        queries = query_variants(category, subcategory, description, limit=4)
        allow_animated = requires_animation(description, subcategory)
        allowed_terms = risk_term_allowlist(category, subcategory, description)
        seen_ids: set[str] = set()
        discovered = 0

        for query in queries:
            if not self.running:
                break

            search_results = await self._yt_search(query, max_results=6)

            # Stage 1: cheap text-risk reject + dedupe
            survivors = []
            for vid in search_results:
                vid_id = vid.get("video_id")
                if not vid_id or vid_id in seen_ids:
                    continue
                seen_ids.add(vid_id)

                if await self.db.candidate_videos.find_one({"video_id": vid_id}, {"_id": 1}):
                    self._bump_reject("duplicate")
                    continue

                risky, term = is_text_risky(
                    vid.get("title", ""),
                    vid.get("channel_name", ""),
                    vid.get("description", ""),
                    allow_animated=allow_animated,
                    allowed_terms=allowed_terms,
                )
                if risky:
                    self._bump_reject("text_risk")
                    logger.debug("Rejected %s (text risk: %s)", vid_id, term)
                    continue

                relevant, reason = is_text_relevant(
                    category,
                    subcategory,
                    description,
                    vid.get("title", ""),
                    vid.get("channel_name", ""),
                    vid.get("description", ""),
                )
                if not relevant:
                    self._bump_reject("category_mismatch")
                    logger.debug("Rejected %s (category mismatch: %s)", vid_id, reason)
                    continue
                survivors.append(vid)

            # Cap enrichment per query — metadata fetch is the slow step.
            survivors = survivors[:3]

            # Stage 2: enrich with real metadata, then assess against hard rules.
            for vid in survivors:
                if not self.running:
                    break
                meta = await self._yt_metadata(vid["video_id"])
                if not meta:
                    self._bump_reject("enrich_fail")
                    continue

                passed, reason = assess_video(meta)
                if not passed:
                    self._bump_reject("tech_fail")
                    logger.debug("Rejected %s (tech: %s)", vid["video_id"], reason)
                    continue

                # Build the final candidate doc using the real (post-enrichment) metadata
                doc = {
                    "video_id": vid["video_id"],
                    "youtube_url": meta.get("webpage_url") or vid.get("youtube_url"),
                    "title": meta.get("title") or vid.get("title", ""),
                    "channel_name": meta.get("channel") or meta.get("uploader") or vid.get("channel_name", ""),
                    "duration": int(meta.get("duration") or 0),
                    "resolution": f"{int(meta.get('width') or 0)}x{int(meta.get('height') or 0)}",
                    "fps": int(round(float(meta.get("fps") or 0))),
                    "audio_sample_rate": int(meta.get("asr") or 0),
                    "aspect_ratio": "16:9",
                    "thumbnail_url": vid.get("thumbnail_url") or (meta.get("thumbnail") or ""),
                    "category": category,
                    "subcategory": subcategory,
                    "description": description,
                    "status": "NEW",
                    "discovered_by": "cron",
                    "search_query": query,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                try:
                    await self.db.candidate_videos.insert_one(doc)
                    discovered += 1
                except Exception:
                    # Duplicate key (race vs another cron tick)
                    self._bump_reject("duplicate")

            # Small delay between queries to avoid rate limits
            await asyncio.sleep(3)

        return discovered

    def _bump_reject(self, reason: str) -> None:
        self.stats["total_rejected"] += 1
        if reason in self.stats["reject_breakdown"]:
            self.stats["reject_breakdown"][reason] += 1

    # ---------------------------------------------------------------- yt-dlp
    async def _yt_search(self, query, max_results=6):
        """Flat ytsearch — fast, returns titles + IDs only."""
        ytdlp = resolve_bin("yt-dlp")
        if not ytdlp:
            logger.error("yt-dlp binary not found — skipping search")
            return []
        cmd = [
            ytdlp,
            f"ytsearch{max_results}:{query}",
            "--dump-json",
            "--no-download",
            "--flat-playlist",
            "--no-warnings",
            "--quiet",
        ]
        cookies = get_cookies_path()
        if cookies:
            cmd.extend(["--cookies", cookies])

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=45)
            results = []
            for line in stdout.decode().strip().split("\n"):
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                vid_id = data.get("id", "")
                if not vid_id:
                    continue
                thumb = ""
                thumbnails = data.get("thumbnails") or []
                if thumbnails:
                    thumb = thumbnails[-1].get("url", "")
                if not thumb:
                    thumb = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                results.append({
                    "video_id": vid_id,
                    "youtube_url": data.get("url") or data.get("webpage_url") or f"https://www.youtube.com/watch?v={vid_id}",
                    "title": data.get("title", ""),
                    "channel_name": data.get("channel") or data.get("uploader") or "",
                    "description": data.get("description", "") or "",
                    "thumbnail_url": thumb,
                })
            return results
        except asyncio.TimeoutError:
            return []
        except Exception as e:
            logger.error("yt-dlp cron search error: %s", e)
            return []

    async def _yt_metadata(self, video_id: str) -> dict | None:
        """Fetch full metadata for a single video (width/height/fps/asr/duration)."""
        ytdlp = resolve_bin("yt-dlp")
        if not ytdlp:
            return None
        cmd = [
            ytdlp,
            f"https://www.youtube.com/watch?v={video_id}",
            "--dump-json",
            "--no-download",
            "--no-warnings",
            "--quiet",
            "--skip-download",
        ]
        cookies = get_cookies_path()
        if cookies:
            cmd.extend(["--cookies", cookies])

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
            out = stdout.decode().strip()
            if not out:
                logger.debug("yt-dlp metadata empty for %s: %s", video_id, stderr.decode()[:200])
                return None
            # Some queries return multiple JSON lines (playlist) — take first valid object.
            for line in out.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
            return None
        except asyncio.TimeoutError:
            logger.debug("yt-dlp metadata timeout for %s", video_id)
            return None
        except Exception as e:
            logger.error("yt-dlp metadata error for %s: %s", video_id, e)
            return None
