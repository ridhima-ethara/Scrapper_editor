"""One-time export: sample 40-50 candidate YouTube links across all
(category, subcategory) pairs into an Excel workbook.

Run:
    cd /app/backend && python3 export_youtube_links.py
"""
import asyncio
import os
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

import pandas as pd  # noqa: E402
from pgdb import PostgresDocumentDB  # noqa: E402

TARGET_TOTAL = 500  # export all eligible candidates (caps high to grab everything)
OUT_PATH = str(Path(__file__).resolve().parent / "youtube_links_export.xlsx")


async def main():
    dsn = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("POSTGRES_DSN")
        or os.environ.get("POSTGRES_URL")
    )
    if not dsn:
        raise RuntimeError("DATABASE_URL (or POSTGRES_DSN / POSTGRES_URL) is required")
    db = PostgresDocumentDB(dsn)
    await db.connect()
    try:
        # Eligible = passed all discovery constraints (1080p-class, near-16:9, 48 kHz,
        # >=30s, not live, not Shorts, audio present, non-animated unless requested).
        cursor = db.candidate_videos.find(
            {"status": {"$in": ["NEW", "IN_REVIEW", "APPROVED"]}},
            {"_id": 0},
        ).sort("created_at", -1)
        cands = await cursor.to_list(5000)
        print(f"Eligible candidates: {len(cands)}")

        buckets = defaultdict(list)
        for v in cands:
            buckets[(v.get("category"), v.get("subcategory"))].append(v)
        print(f"Unique (cat, sub) pairs available: {len(buckets)}")

        # Round-robin pick across pairs so every available subcategory shows up.
        picked = []
        pair_keys = sorted(buckets.keys())
        while len(picked) < TARGET_TOTAL:
            progress = False
            for k in pair_keys:
                if len(picked) >= TARGET_TOTAL:
                    break
                if buckets[k]:
                    picked.append(buckets[k].pop(0))
                    progress = True
            if not progress:
                break
        print(f"Picked: {len(picked)}")

        columns = [
            "Category",
            "Subcategory",
            "Subcategory Description",
            "Title",
            "Channel",
            "YouTube URL",
            "Video ID",
            "Duration (sec)",
            "Resolution",
            "FPS",
            "Audio Sample Rate (Hz)",
            "Aspect Ratio",
            "Status",
            "Discovered At",
            "Search Query",
        ]

        rows = [
            {
                "Category": v.get("category"),
                "Subcategory": v.get("subcategory"),
                "Subcategory Description": v.get("description"),
                "Title": v.get("title"),
                "Channel": v.get("channel_name"),
                "YouTube URL": v.get("youtube_url"),
                "Video ID": v.get("video_id"),
                "Duration (sec)": v.get("duration"),
                "Resolution": v.get("resolution"),
                "FPS": v.get("fps"),
                "Audio Sample Rate (Hz)": v.get("audio_sample_rate"),
                "Aspect Ratio": v.get("aspect_ratio"),
                "Status": v.get("status"),
                "Discovered At": v.get("created_at"),
                "Search Query": v.get("search_query"),
            }
            for v in picked
        ]

        df = pd.DataFrame(rows, columns=columns)
        if not df.empty:
            df = df.sort_values(by=["Category", "Subcategory", "Channel"], kind="stable")

        summary_df = (
            df.groupby(["Category", "Subcategory"]).size().reset_index(name="Count")
        )

        with pd.ExcelWriter(OUT_PATH, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="YouTube Links", index=False)
            summary_df.to_excel(writer, sheet_name="Coverage Summary", index=False)

            for sheet_name, frame in [("YouTube Links", df), ("Coverage Summary", summary_df)]:
                ws = writer.sheets[sheet_name]
                for i, col in enumerate(frame.columns, 1):
                    max_len = max(
                        [len(str(col))]
                        + [len(str(v)) for v in frame[col].head(200).tolist()]
                    )
                    ws.column_dimensions[
                        ws.cell(row=1, column=i).column_letter
                    ].width = min(max_len + 2, 60)

        print(f"Wrote: {OUT_PATH}  rows={len(df)}  unique_pairs={summary_df.shape[0]}")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
