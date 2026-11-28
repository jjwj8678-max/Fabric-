from pathlib import Path
from typing import Any, Dict, List

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
import yt_dlp

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Liquid Music Server", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def serve_index() -> FileResponse:
    root_index = BASE_DIR / "index.html"
    if root_index.exists():
        return FileResponse(root_index)
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "version": "2.0.0"}


@app.get("/api/search")
def search_tracks(
    q: str = Query(..., min_length=1, description="اسم الأغنية أو الفنان"),
    limit: int = Query(15, ge=1, le=25),
) -> Dict[str, List[Dict[str, Any]]]:
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            result = ydl.extract_info(f"ytsearch{limit}:{q}", download=False)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"فشل البحث: {exc}")

    entries = (result or {}).get("entries") or []
    tracks: List[Dict[str, Any]] = []
    for item in entries:
        if not item or not item.get("id"):
            continue
        vid = str(item["id"])
        tracks.append(
            {
                "id": vid,
                "ytId": vid,
                "engine": "youtube",
                "title": item.get("title") or "مقطع بدون عنوان",
                "artist": item.get("channel") or item.get("uploader") or "YouTube",
                "duration": int(item.get("duration") or 0),
                "artwork": f"/api/artwork/{vid}",
                "sourceUrl": f"https://www.youtube.com/watch?v={vid}",
            }
        )
    return {"results": tracks}


@app.get("/api/artwork/{video_id}")
async def proxy_artwork(video_id: str) -> Response:
    candidates = [
        f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
    ]
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        for img_url in candidates:
            try:
                r = await client.get(img_url)
                if r.status_code == 200 and r.content:
                    return Response(
                        content=r.content,
                        media_type=r.headers.get("content-type", "image/jpeg"),
                        headers={
                            "Cache-Control": "public, max-age=86400",
                            "Access-Control-Allow-Origin": "*",
                        },
                    )
            except Exception:
                continue
    raise HTTPException(status_code=404, detail="Artwork not found")
