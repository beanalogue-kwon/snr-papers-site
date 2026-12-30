#!/usr/bin/env python3
"""Rebuild the lab's paper and video JSON from the live sources.

Sources
  · Google Sheets  SNR_Publications_DB (public CSV export)
  · YouTube RSS    @deuonp (channel UCbg9p5Pc5rNDiDa7o0MP2fg) — no API key needed

Outputs
  --app   papers.json for the publications app (papers.beanalogue.com)
  --site  data/papers.json + data/videos.json for the lab site (beanalogue.com)

Only files whose content changed are rewritten, so the daily workflow
commits nothing when nothing changed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from topic_rules import classify_str  # 주제(키워드) 정규화 + 다중 태깅 규칙

SHEET_ID = "188NBAZY8oi-YnIA4gEXbbqdL1GH4oD7i4T6HU3rSa_w"
SHEET_CSV = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid=0"
CHANNEL_ID = "UCbg9p5Pc5rNDiDa7o0MP2fg"
RSS = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
UA = {"User-Agent": "Mozilla/5.0 (compatible; SRLab-content-sync/1.0)"}


def fetch(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ------------------------------------------------------------------ papers --
def load_rows(csv_bytes: bytes) -> list[dict]:
    text = csv_bytes.decode("utf-8-sig", "replace")
    return list(csv.DictReader(io.StringIO(text)))


def clean(s: str | None) -> str:
    return (s or "").strip()


def norm_role(role: str) -> str:
    role = clean(role)
    parts = []
    if "제1" in role:
        parts.append("제1저자")
    if "교신" in role:
        parts.append("교신저자")
    if not parts and role:
        parts = [role]
    return "·".join(parts)


def rows_to_publications(rows: list[dict]) -> list[dict]:
    pubs, seen = [], set()
    for r in rows:
        pid = clean(r.get("id"))
        title = clean(r.get("title"))
        if not title:
            continue
        key = pid or hashlib.md5(title.lower().encode()).hexdigest()[:10]
        if key in seen:
            continue
        seen.add(key)
        year = clean(r.get("year"))
        try:
            year_val = int(year)
        except ValueError:
            year_val = None
        doi = clean(r.get("doi"))
        url = clean(r.get("url")) or (f"https://doi.org/{doi}" if doi else "")
        pubs.append({
            "id": key,
            "year": year_val,
            "title": title,
            "authors": clean(r.get("authors")),
            "journal": clean(r.get("journal")),
            "citation": clean(r.get("citation")),
            "doi": doi,
            "url": url,
            "indexType": clean(r.get("index_type")),
            # 시트의 자유입력 태그를 정본 주제로 정규화하고, 제목·초록·기존 태그로
            # 뒷받침되는 모든 주제를 다중 태깅한다 (중복 라벨 재유입 차단).
            "tags": classify_str(r.get("tags"), title, clean(r.get("abstract")), key),
            "role": norm_role(r.get("role")),
            "volume": clean(r.get("volume")),
            "issue": clean(r.get("issue")),
            "pages": clean(r.get("pages")),
            "abstract": clean(r.get("abstract")),
            "studyType": clean(r.get("study_type")),
            "youtubeKo": clean(r.get("youtube_ko")),
            "youtubeEn": clean(r.get("youtube_en")),
            "shortsStatus": clean(r.get("shorts_status")),
        })
    pubs.sort(key=lambda p: (p["year"] or 0, p["id"]), reverse=True)
    return pubs


def summarise(pubs: list[dict]) -> dict:
    this_year = datetime.now().year
    s = {"total": len(pubs), "scie": 0, "ssci": 0, "esci": 0, "kci": 0, "etc": 0,
         "thisYear": 0, "firstAuthor": 0, "corresponding": 0, "withAbstract": 0,
         "withVideo": 0}
    for p in pubs:
        k = (p.get("indexType") or "").upper()
        if k == "SCIE":
            s["scie"] += 1
        elif k == "SSCI":
            s["ssci"] += 1
        elif k == "ESCI":
            s["esci"] += 1
        elif k == "KCI":
            s["kci"] += 1
        else:
            s["etc"] += 1
        if p.get("year") == this_year:
            s["thisYear"] += 1
        if "제1저자" in p.get("role", ""):
            s["firstAuthor"] += 1
        if "교신" in p.get("role", ""):
            s["corresponding"] += 1
        if p.get("abstract"):
            s["withAbstract"] += 1
        if p.get("youtubeKo") or p.get("youtubeEn"):
            s["withVideo"] += 1
    s["scieSSCI"] = s["scie"] + s["ssci"]
    return s


def facets(pubs: list[dict]) -> tuple[list, list, list]:
    years: dict[int, int] = {}
    tags: dict[str, int] = {}
    types: dict[str, int] = {}
    for p in pubs:
        if p.get("year"):
            years[p["year"]] = years.get(p["year"], 0) + 1
        for t in (p.get("tags") or "").split(","):
            t = t.strip()
            if t:
                tags[t] = tags.get(t, 0) + 1
        st = p.get("studyType")
        if st:
            types[st] = types.get(st, 0) + 1
    y = [{"year": k, "count": v} for k, v in sorted(years.items(), reverse=True)]
    tg = [{"tag": k, "count": v} for k, v in sorted(tags.items(), key=lambda x: -x[1])]
    ts = [{"type": k, "count": v} for k, v in sorted(types.items(), key=lambda x: -x[1])]
    return y, tg, ts


# ------------------------------------------------------------------ videos --
def load_videos(xml_bytes: bytes) -> list[dict]:
    ns = {"a": "http://www.w3.org/2005/Atom",
          "yt": "http://www.youtube.com/xml/schemas/2015",
          "m": "http://search.yahoo.com/mrss/"}
    root = ET.fromstring(xml_bytes)
    out = []
    for e in root.findall("a:entry", ns):
        vid = e.findtext("yt:videoId", namespaces=ns)
        if not vid:
            continue
        title = (e.findtext("a:title", namespaces=ns) or "").strip()
        published = e.findtext("a:published", namespaces=ns) or ""
        group = e.find("m:group", ns)
        thumb = ""
        if group is not None:
            t = group.find("m:thumbnail", ns)
            if t is not None:
                thumb = t.get("url", "")
        out.append({
            "id": vid,
            "title": title,
            "published": published,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "thumbnail": thumb or f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
        })
    return out


# ------------------------------------------------------------------- write --
def write_if_changed(path: Path, payload: str, ignore: tuple[str, ...] = ("updated",)) -> bool:
    """Write only when the content really differs.

    The ``updated`` stamps move on every run, so they are ignored when
    comparing — otherwise the workflow would commit every single day."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            new = json.loads(payload)
            for key in ignore:
                old.pop(key, None)
                new.pop(key, None)
            for obj in (old.get("stats"), new.get("stats")):
                if isinstance(obj, dict):
                    for key in ignore:
                        obj.pop(key, None)
            if old == new:
                return False
        except (ValueError, AttributeError):
            pass
    path.write_text(payload, encoding="utf-8")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", action="store_true", help="write papers.json for the publications app")
    ap.add_argument("--site", action="store_true", help="write data/*.json for the lab site")
    ap.add_argument("--root", default=".", help="repository root")
    args = ap.parse_args()
    if not (args.app or args.site):
        ap.error("choose --app and/or --site")

    root = Path(args.root).resolve()
    stamp = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")

    try:
        rows = load_rows(fetch(SHEET_CSV))
    except Exception as exc:  # keep the previous JSON rather than emptying the site
        print(f"sheet fetch failed: {exc}", file=sys.stderr)
        return 1

    pubs = rows_to_publications(rows)
    summary = summarise(pubs)
    years, tags, types = facets(pubs)
    print(f"papers: {len(pubs)} (SCIE {summary['scie']}, KCI {summary['kci']}, "
          f"this year {summary['thisYear']})")

    changed = []
    if args.app:
        payload = json.dumps({
            "ok": True,
            "updatedAt": stamp,
            "summary": summary,
            "years": years,
            "tags": tags,
            "publications": pubs,
            "studyTypes": types,
        }, ensure_ascii=False, separators=(",", ":"))
        if write_if_changed(root / "papers.json", payload, ("updated", "updatedAt")):
            changed.append("papers.json")

    if args.site:
        light = [{
            "id": p["id"], "year": p["year"], "title": p["title"], "journal": p["journal"],
            "doi": p["doi"], "url": p["url"], "index_type": p["indexType"], "role": p["role"],
        } for p in pubs]
        site_payload = json.dumps({
            "updated": stamp,
            "stats": {
                "total": summary["total"],
                "scie_ssci": summary["scieSSCI"],
                "kci": summary["kci"],
                "this_year": summary["thisYear"],
                "updated": stamp,
            },
            "papers": light,
        }, ensure_ascii=False, separators=(",", ":"))
        if write_if_changed(root / "data" / "papers.json", site_payload):
            changed.append("data/papers.json")

        try:
            videos = load_videos(fetch(RSS))
        except Exception as exc:
            print(f"rss fetch failed: {exc}", file=sys.stderr)
            videos = None
        if videos is not None:
            print(f"videos: {len(videos)}")
            vid_payload = json.dumps({"updated": stamp, "channel": CHANNEL_ID,
                                      "videos": videos},
                                     ensure_ascii=False, separators=(",", ":"))
            if write_if_changed(root / "data" / "videos.json", vid_payload):
                changed.append("data/videos.json")

    print("changed: " + (", ".join(changed) if changed else "nothing"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
