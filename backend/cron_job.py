"""
Background Cron Job: 24/7 Video Discovery for all categories.
Runs continuously, cycling through all 38 categories.
Applies content-specific search filters per category type.
"""
import asyncio
import json
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Search modifiers per category type
CATEGORY_SEARCH_MODIFIERS = {
    "AV_SYNC_SOUND_EFFECTS": {
        "modifiers": ["no music", "real sound", "natural audio", "foley"],
        "exclude": ["-music", "-remix", "-song"],
        "type": "natural"
    },
    "MULTI_SPEAKER_DIALOGUE": {
        "modifiers": ["real conversation", "natural dialogue", "interview"],
        "exclude": ["-music", "-song"],
        "type": "natural"
    },
    "HIGH_MOTION_ACTION": {
        "modifiers": ["raw footage", "no commentary", "no music"],
        "exclude": ["-commentary", "-reaction", "-music"],
        "type": "natural"
    },
    "PERSON_EMOTING": {
        "modifiers": ["real reaction", "genuine emotion", "candid"],
        "exclude": ["-music", "-song"],
        "type": "natural"
    },
}

# Sports subcategories that specifically need no commentary
SPORTS_SUBCATEGORIES = [
    "Sports Gameplay", "Combat Sports", "Racing & Speed", "Water Sports",
    "Gymnastics & Acrobatics", "Track & Field", "Winter & Ice Sports",
    "Racket & Individual Sports", "Team & Field Sports",
    "Martial Arts & Fighting", "Extreme & Action Sports"
]

# Animated subcategories
ANIMATED_SUBCATEGORIES = [
    "Object & Character Speech"
]


def build_search_queries(category, subcategory, description):
    """Build optimized search queries with content-type modifiers."""
    sub_clean = subcategory.replace("&", "and")
    desc_words = description.split()
    short_desc = " ".join(desc_words[:5])
    short_desc = short_desc.replace("—", " ").replace("–", " ").replace(",", "")

    cat_config = CATEGORY_SEARCH_MODIFIERS.get(category, {})
    modifiers = cat_config.get("modifiers", [])

    # Special handling for sports: add "no commentary"
    is_sports = subcategory in SPORTS_SUBCATEGORIES
    # Special handling for animated
    is_animated = subcategory in ANIMATED_SUBCATEGORIES

    queries = []

    if is_animated:
        queries.append(f"{sub_clean} animation cartoon")
        queries.append(f"{sub_clean} animated video")
        queries.append(f"animated {short_desc}")
    elif is_sports:
        queries.append(f"{sub_clean} raw footage no commentary no music")
        queries.append(f"{sub_clean} pure gameplay")
        queries.append(f"{sub_clean} ambient sound only")
        queries.append(f"{sub_clean} stadium atmosphere no commentary")
    else:
        queries.append(f"{sub_clean} {short_desc}")
        queries.append(f"{sub_clean} natural sound no music")
        queries.append(f"{sub_clean} real footage")

    if modifiers:
        queries.append(f"{sub_clean} {modifiers[0]}")

    return queries[:4]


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
            "cycle_count": 0,
            "errors": 0,
            "status": "stopped"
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
                logger.info(f"Starting discovery cycle #{self.stats['cycle_count']} for {len(categories)} categories")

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
                        queries = build_search_queries(category, subcategory, description)
                        discovered = 0

                        for query in queries:
                            if not self.running:
                                break
                            results = await self._yt_search(query, max_results=4)
                            for vid in results:
                                existing = await self.db.candidate_videos.find_one({"video_id": vid["video_id"]})
                                if not existing:
                                    vid["category"] = category
                                    vid["subcategory"] = subcategory
                                    vid["description"] = description
                                    vid["status"] = "NEW"
                                    vid["discovered_by"] = "cron"
                                    vid["created_at"] = datetime.now(timezone.utc).isoformat()
                                    try:
                                        await self.db.candidate_videos.insert_one(vid)
                                        discovered += 1
                                    except Exception:
                                        pass  # Duplicate key

                            # Small delay between queries to avoid rate limits
                            await asyncio.sleep(3)

                        self.stats["total_discovered"] += discovered
                        if discovered > 0:
                            logger.info(f"Cron: Discovered {discovered} new videos for {category}/{subcategory}")

                    except Exception as e:
                        self.stats["errors"] += 1
                        logger.error(f"Cron error for {category}/{subcategory}: {e}")

                    # Delay between categories (2 minutes)
                    await asyncio.sleep(120)

                # After full cycle, wait 5 minutes before next cycle
                logger.info(f"Cycle #{self.stats['cycle_count']} complete. Total discovered: {self.stats['total_discovered']}")
                await asyncio.sleep(300)

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.stats["errors"] += 1
                logger.error(f"Cron loop error: {e}")
                await asyncio.sleep(60)

    async def _yt_search(self, query, max_results=4):
        """Search YouTube via yt-dlp."""
        cmd = [
            "/root/.venv/bin/yt-dlp",
            f"ytsearch{max_results}:{query}",
            "--dump-json",
            "--no-download",
            "--flat-playlist",
            "--no-warnings",
            "--quiet"
        ]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=45)
            results = []
            for line in stdout.decode().strip().split('\n'):
                if line.strip():
                    try:
                        data = json.loads(line)
                        thumb = ""
                        thumbnails = data.get("thumbnails", [])
                        if thumbnails:
                            thumb = thumbnails[-1].get("url", "")
                        if not thumb and data.get("id"):
                            thumb = f"https://i.ytimg.com/vi/{data['id']}/hqdefault.jpg"

                        vid = {
                            "video_id": data.get("id", ""),
                            "youtube_url": data.get("url", data.get("webpage_url", f"https://www.youtube.com/watch?v={data.get('id', '')}")),
                            "title": data.get("title", ""),
                            "channel_name": data.get("channel", data.get("uploader", "")),
                            "duration": data.get("duration", 0) or 0,
                            "resolution": f"{data.get('width', 0) or 0}x{data.get('height', 0) or 0}",
                            "fps": data.get("fps", 0) or 0,
                            "audio_sample_rate": data.get("asr", 0) or 0,
                            "aspect_ratio": data.get("aspect_ratio", "16:9"),
                            "thumbnail_url": thumb,
                        }
                        if vid["video_id"]:
                            results.append(vid)
                    except json.JSONDecodeError:
                        continue
            return results
        except asyncio.TimeoutError:
            return []
        except Exception as e:
            logger.error(f"yt-dlp cron search error: {e}")
            return []
