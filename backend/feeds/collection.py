from __future__ import annotations

import hashlib
import html
import json
import logging
import math
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from time import mktime
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import feedparser
import requests

from feeds.database import connect
from feeds.releases import release_classification
from system.settings import (
    MAX_ITEMS,
    load_profile_config,
    load_sources_config,
    utcnow,
)
from system.state import collection_state, state_lock

ProgressCallback = Callable[[str, str, int, int], None]
logger = logging.getLogger("collect")
SOURCE_KEY_TAGS = {
    "recherche": "recherche",
    "LLM": "llm",
    "IA Agentique": "agents",
    "Orchestration": "deploiement",
    "RAG": "rag",
    "Cloud": "cloud",
    "HPC": "hpc",
    "Deep Learning": "entrainement",
    "Ops": "deploiement",
    "Monitoring": "observabilite",
    "Politique": "reglementation",
    "Newsletter": "recherche",
    "Cybersécurité": "securite",
    "Appels à projets": "financement",
}
PIPELINE_RANGES = {
    "fetch": (0, 45),
    "storage": (45, 55),
    "embedding": (55, 75),
    "summary": (75, 97),
    "telegram": (97, 100),
}


def _pipeline_progress(stage: str, label: str, completed: int, total: int) -> None:
    start, end = PIPELINE_RANGES[stage]
    fraction = min(1.0, max(0.0, completed / total)) if total else 0.0
    with state_lock:
        collection_state["progress"].update(
            stage=stage,
            label=label,
            percent=round(start + (end - start) * fraction, 1),
            completed=completed,
            total=total,
        )


def _clean_text(value: Any) -> str:
    text = html.unescape(str(value or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def _normalize_url(value: str) -> str:
    parsed = urlparse(value.strip())
    ignored = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source"}
    query = [
        (key, val)
        for key, val in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in ignored
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            "",
            urlencode(query, doseq=True),
            "",
        )
    )


def _published_at(entry: Any) -> str:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        if parsed := entry.get(key):
            return datetime.fromtimestamp(mktime(parsed), timezone.utc).isoformat()
    return ""


def _is_recent(published_at: str, max_age_days: int) -> bool:
    if not published_at:
        return True
    try:
        published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    except ValueError:
        return True
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    return published >= cutoff


def _score(
    title: str,
    summary: str,
    taxonomy: dict[str, list[str]],
    priority: int,
    published_at: str,
    collected_at: str,
    max_age_days: int,
    now: datetime | None = None,
    forced_tags: list[str] | None = None,
    profile: dict[str, Any] | None = None,
) -> tuple[int, list[str]]:
    text = f"{title} {summary}".casefold()
    tags = [
        tag
        for tag, aliases in taxonomy.items()
        if any(
            re.search(rf"(?<!\w){re.escape(alias.casefold())}(?!\w)", text)
            for alias in aliases
        )
    ]
    for tag in forced_tags or []:
        if tag in taxonomy and tag not in tags:
            tags.append(tag)
    profile_bonus = 0
    for interest in (profile or {}).get("interests", []):
        interest_tags = set(interest.get("tags", []))
        keywords = [str(value).casefold() for value in interest.get("keywords", [])]
        if interest_tags.intersection(tags) or any(
            keyword in text for keyword in keywords
        ):
            profile_bonus += int(interest.get("weight", 0)) * 2
    excluded = (profile or {}).get("exclude", {})
    excluded_tags = set(excluded.get("tags", []))
    excluded_keywords = [
        str(value).casefold() for value in excluded.get("keywords", [])
    ]
    exclusion_penalty = (
        30
        if excluded_tags.intersection(tags)
        or any(keyword in text for keyword in excluded_keywords)
        else 0
    )
    relevance = max(
        0, min(60, 10 + len(tags) * 10 + min(20, profile_bonus) - exclusion_penalty)
    )
    priority_points = {0: 35, 1: 25, 2: 12, 3: 0}.get(priority, 0)
    reference = published_at or collected_at
    freshness = 0
    try:
        published = datetime.fromisoformat(reference.replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        age_days = max(0.0, (current - published).total_seconds() / 86_400)
        half_life_days = max_age_days / 2
        freshness = round(15 * math.exp(-math.log(2) * age_days / half_life_days))
    except (AttributeError, ValueError):
        pass
    return min(100, relevance + priority_points + freshness), tags


def _source_tags(source: dict[str, Any]) -> list[str]:
    tags = [
        tag for tag in source.get("tags", []) if isinstance(tag, str) and tag.strip()
    ]
    for key in source.get("keys", []):
        tag = SOURCE_KEY_TAGS.get(key)
        if tag and tag not in tags:
            tags.append(tag)
    is_release_feed = bool(
        re.search(r"\breleases\b", str(source.get("name", "")), re.I)
        or re.search(
            r"/releases(?:\.atom)?(?:[?#]|$)", str(source.get("url", "")), re.I
        )
    )
    if is_release_feed and "releases" not in tags:
        tags.append("releases")
    return tags


def fetch_source(
    category: dict[str, Any],
    source: dict[str, Any],
    force: bool = False,
    max_age_days: int | None = None,
    taxonomy: dict[str, list[str]] | None = None,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    name = str(source.get("name", "source"))
    url = str(source.get("url", ""))
    started = time.perf_counter()
    health = {
        "source": name,
        "category": category.get("name", ""),
        "url": url,
        "last_attempt_at": utcnow(),
        "last_success_at": None,
        "latency_ms": 0,
        "http_status": None,
        "last_error": None,
        "last_item_count": 0,
    }
    if source.get("enabled", True) is False and not force:
        return {"articles": [], "health": health}

    try:
        response = requests.get(
            url,
            timeout=20,
            headers={
                "User-Agent": "Argos/2.0 (+local RSS reader)",
                "Accept": "application/rss+xml, application/atom+xml, text/xml",
            },
        )
        health["http_status"] = response.status_code
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        if max_age_days is None or taxonomy is None:
            source_config = load_sources_config()
            if max_age_days is None:
                max_age_days = int(
                    source_config.get("collection", {}).get("max_age_days", 14)
                )
            if taxonomy is None:
                taxonomy = source_config.get("tags", {})
        max_items = int(source.get("max_items", MAX_ITEMS))
        articles = []
        for entry in feed.entries:
            if len(articles) >= max_items:
                break
            title = _clean_text(entry.get("title"))
            raw_url = str(entry.get("link", "")).strip()
            if not title or not raw_url:
                continue
            published_at = _published_at(entry)
            if not _is_recent(published_at, max_age_days):
                continue
            summary = _clean_text(entry.get("summary", entry.get("description", "")))[
                :1200
            ]
            normalized_url = _normalize_url(raw_url)
            now = utcnow()
            score, tags = _score(
                title,
                summary,
                taxonomy,
                int(source.get("priorité", 3)),
                published_at,
                now,
                max_age_days,
                forced_tags=_source_tags(source),
                profile=profile,
            )
            # filtrage avant stockage ; absent des profils historiques
            filters = (profile or {}).get("filter", {})
            text = f"{title} {summary}".casefold()
            matches = {}
            for rule in ("include", "exclude"):
                selected_tags = filters.get(f"{rule}_tags", [])
                keywords = filters.get(f"{rule}_keywords", [])
                tag_match = any(tag in tags for tag in selected_tags)
                keyword_match = any(keyword.casefold() in text for keyword in keywords)
                matches[rule] = tag_match or keyword_match
            has_inclusions = filters.get("include_tags") or filters.get(
                "include_keywords"
            )
            if matches["exclude"] or (has_inclusions and not matches["include"]):
                continue

            release_importance, release_reason = release_classification(
                title, summary, tags
            )
            articles.append(
                {
                    "id": hashlib.sha256(normalized_url.encode()).hexdigest(),
                    "title": title[:500],
                    "url": raw_url,
                    "normalized_url": normalized_url,
                    "source": name,
                    "category": str(category["name"]),
                    "summary": summary,
                    "published_at": published_at,
                    "collected_at": now,
                    "first_seen_at": now,
                    "score": score,
                    "tags": tags,
                    "release_importance": release_importance,
                    "release_reason": release_reason,
                    "content_fingerprint": hashlib.sha256(
                        f"{title.lower()}|{summary.lower()}".encode()
                    ).hexdigest(),
                    "duplicate_of": None,
                }
            )
        health.update(last_success_at=utcnow(), last_item_count=len(articles))
        return {"articles": articles, "health": health}
    except Exception as exc:
        health["last_error"] = str(exc)[:500]
        return {"articles": [], "health": health}
    finally:
        health["latency_ms"] = int((time.perf_counter() - started) * 1000)


def save_source_health(health: dict[str, Any]) -> None:
    success = health["last_error"] is None
    with connect() as connection:
        connection.execute(
            """INSERT INTO source_health (
                source, category, url, last_attempt_at, last_success_at,
                latency_ms, http_status, last_error, last_item_count,
                total_successes, total_failures
            ) VALUES (
                :source, :category, :url, :last_attempt_at, :last_success_at,
                :latency_ms, :http_status, :last_error, :last_item_count,
                :success, :failure
            ) ON CONFLICT(source) DO UPDATE SET
                category=excluded.category, url=excluded.url,
                last_attempt_at=excluded.last_attempt_at,
                last_success_at=COALESCE(excluded.last_success_at, source_health.last_success_at),
                latency_ms=excluded.latency_ms, http_status=excluded.http_status,
                last_error=excluded.last_error,
                last_item_count=excluded.last_item_count,
                total_successes=source_health.total_successes+excluded.total_successes,
                total_failures=source_health.total_failures+excluded.total_failures
            """,
            {**health, "success": int(success), "failure": int(not success)},
        )


def _similarity(left: dict[str, Any], right: sqlite3.Row) -> float:
    title = SequenceMatcher(
        None, left["title"].lower(), str(right["title"] or "").lower()
    ).ratio()
    summary = SequenceMatcher(
        None, left["summary"].lower()[:600], str(right["summary"] or "").lower()[:600]
    ).ratio()
    return title * 0.72 + summary * 0.28


def _persist_articles(items: list[dict[str, Any]]) -> dict[str, Any]:
    if not items:
        return {"stored": 0, "new": 0, "duplicates": 0, "new_items": []}
    new_items = []
    duplicates = 0
    with connect() as connection:
        candidates = connection.execute(
            """SELECT id, title, summary, duplicate_of FROM articles
            WHERE duplicate_of IS NULL
            ORDER BY COALESCE(published_at, collected_at) DESC LIMIT 500"""
        ).fetchall()
        for item in items:
            existed = connection.execute(
                "SELECT 1 FROM articles WHERE id=?", (item["id"],)
            ).fetchone()
            if not existed:
                best = max(
                    (
                        (_similarity(item, row), row)
                        for row in candidates
                        if row["id"] != item["id"]
                    ),
                    default=(0.0, None),
                    key=lambda pair: pair[0],
                )
                if best[1] and best[0] >= 0.90:
                    item["duplicate_of"] = best[1]["id"]
                    duplicates += 1
                else:
                    new_items.append(item)
                    candidates.append(item)
            connection.execute(
                """INSERT INTO articles (
                    id,title,url,normalized_url,source,category,summary,published_at,
                    collected_at,first_seen_at,score,tags,content_fingerprint,duplicate_of,
                    release_importance,release_reason
                ) VALUES (
                    :id,:title,:url,:normalized_url,:source,:category,:summary,
                    :published_at,:collected_at,:first_seen_at,:score,:tags,
                    :content_fingerprint,:duplicate_of,:release_importance,:release_reason
                ) ON CONFLICT(id) DO UPDATE SET
                    collected_at=excluded.collected_at, summary=excluded.summary,
                    published_at=excluded.published_at, score=excluded.score,
                    tags=excluded.tags, content_fingerprint=excluded.content_fingerprint,
                    duplicate_of=excluded.duplicate_of,
                    release_importance=excluded.release_importance,
                    release_reason=excluded.release_reason""",
                {**item, "tags": ",".join(item["tags"])},
            )
    return {
        "stored": len(items),
        "new": len(new_items),
        "duplicates": duplicates,
        "new_items": new_items,
    }


def _prune_articles(config: dict[str, Any]) -> int:
    days = max(1, int(config.get("storage", {}).get("retention_days", 60)))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with connect() as connection:
        result = connection.execute(
            "DELETE FROM articles WHERE COALESCE(NULLIF(published_at,''),collected_at) < ?",
            (cutoff,),
        )
    return result.rowcount


def _refresh_scores(config: dict[str, Any], now: datetime | None = None) -> int:
    max_age_days = max(1, int(config.get("collection", {}).get("max_age_days", 14)))
    taxonomy = config.get("tags", {})
    profile = load_profile_config()
    sources = {
        source["name"]: {
            "category": category["name"],
            "priority": int(source.get("priorité", 3)),
            "tags": _source_tags(source),
        }
        for category in config.get("categories", [])
        for source in category.get("sources", [])
    }
    with connect() as connection:
        rows = connection.execute(
            """SELECT id,title,summary,source,category,published_at,collected_at
            FROM articles"""
        ).fetchall()
        updates = []
        for row in rows:
            metadata = sources.get(
                row["source"],
                {"category": row["category"], "priority": 3},
            )
            score, tags = _score(
                row["title"],
                row["summary"] or "",
                taxonomy,
                metadata["priority"],
                row["published_at"] or "",
                row["collected_at"],
                max_age_days,
                now,
                metadata.get("tags", []),
                profile,
            )
            release_importance, release_reason = release_classification(
                row["title"], row["summary"] or "", tags
            )
            updates.append(
                (
                    score,
                    ",".join(tags),
                    metadata["category"],
                    release_importance,
                    release_reason,
                    row["id"],
                )
            )
        connection.executemany(
            """UPDATE articles SET score=?,tags=?,category=?,release_importance=?,
            release_reason=? WHERE id=?""",
            updates,
        )
    return len(updates)


def _start_run(trigger: str) -> int:
    with connect() as connection:
        cursor = connection.execute(
            """INSERT INTO collection_runs (trigger,started_at,status)
            VALUES (?,?,'running')""",
            (trigger, utcnow()),
        )
        return int(cursor.lastrowid)


def _finish_run(
    run_id: int,
    status: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    with connect() as connection:
        connection.execute(
            """UPDATE collection_runs SET finished_at=?,status=?,result_json=?,error=?
            WHERE id=?""",
            (
                utcnow(),
                status,
                json.dumps(result, ensure_ascii=False) if result else None,
                error,
                run_id,
            ),
        )


def _refresh_ai_outputs(
    errors: list[str],
    progress: ProgressCallback = _pipeline_progress,
) -> tuple[
    dict[str, Any],
    dict[str, Any] | None,
    dict[str, Any] | None,
]:
    from rag.indexing import index_status, sync_index

    try:
        index_result = sync_index(progress=progress)
    except Exception as exc:
        logger.warning("Index RAG en échec : %s", exc)
        errors.append(f"Index RAG: {exc}")
        index_result = index_status()

    try:
        from rag.summary_agent import generate_summary

        summary_result = generate_summary(progress=progress)
    except Exception as exc:
        logger.warning("Synthèse en échec : %s", exc)
        errors.append(f"AI Summary: {exc}")
        return index_result, None, None

    try:
        from system.telegram import send_summary_if_pending

        return index_result, summary_result, send_summary_if_pending(progress=progress)
    except Exception as exc:
        logger.warning("Livraison Telegram en échec : %s", exc)
        errors.append(f"Telegram: {exc}")
        return index_result, summary_result, None


def _abort_run(run_id: int | None, exc: Exception) -> None:
    """Record a crashed run as failed and release the collection state."""

    logger.error("Collecte interrompue : %s", exc)
    try:
        if run_id is not None:
            _finish_run(run_id, "failed", error=str(exc))
    except sqlite3.Error:
        logger.exception("Impossible de terminer le run SQLite %s", run_id)
    finally:
        with state_lock:
            collection_state.update(running=False, finished_at=utcnow(), error=str(exc))


def resolve() -> None:
    """Replay the AI outputs (RAG index, report, Telegram) on the stored signals, without fetching."""

    run_id = None
    try:
        run_id = _start_run("resolve")
        errors: list[str] = []
        index_result, summary_result, telegram_result = _refresh_ai_outputs(errors)
        result = {
            "rag_index": index_result,
            "summary": summary_result,
            "telegram": telegram_result,
            "errors": errors,
        }
        _finish_run(run_id, "completed_with_errors" if errors else "completed", result)
        with state_lock:
            collection_state.update(running=False, finished_at=utcnow(), result=result)

        # logging
        log_content = f"Reprise des sorties IA terminée : {len(errors)} erreur(s)"
        logger.info(log_content)
    except Exception as exc:
        _abort_run(run_id, exc)


def collect(trigger: str = "manual") -> None:
    run_id = None
    with state_lock:
        collection_state.update(
            running=True,
            started_at=utcnow(),
            finished_at=None,
            result=None,
            error=None,
            progress={
                "stage": "fetch",
                "label": "Préparation de la collecte",
                "percent": 0,
                "completed": 0,
                "total": 0,
                "failed": 0,
            },
        )
    try:
        run_id = _start_run(trigger)
        config = load_sources_config()
        max_age_days = max(1, int(config.get("collection", {}).get("max_age_days", 14)))
        taxonomy = config.get("tags", {})
        profile = load_profile_config()
        tasks = [
            (category, source)
            for category in config["categories"]
            for source in category.get("sources", [])
            if source.get("enabled", True)
        ]
        articles = []
        errors = []
        logger.info("Collecte %s démarrée : %d sources", trigger, len(tasks))
        with state_lock:
            collection_state["progress"] = {
                "stage": "fetch",
                "label": "Collecte des flux RSS",
                "percent": 0,
                "completed": 0,
                "total": len(tasks),
                "failed": 0,
            }
        with ThreadPoolExecutor(max_workers=min(6, max(1, len(tasks)))) as executor:
            futures = {
                executor.submit(
                    fetch_source,
                    category,
                    source,
                    False,
                    max_age_days,
                    taxonomy,
                    profile,
                ): source.get("name", "source")
                for category, source in tasks
            }
            for future in as_completed(futures):
                result = future.result()
                save_source_health(result["health"])
                articles.extend(result["articles"])
                if result["health"]["last_error"]:
                    logger.warning(
                        "Source %s en échec : %s",
                        futures[future],
                        result["health"]["last_error"],
                    )
                    errors.append(
                        f"{futures[future]}: {result['health']['last_error']}"
                    )
                with state_lock:
                    progress = collection_state["progress"]
                    progress["completed"] += 1
                    completed = progress["completed"]
                    if result["health"]["last_error"]:
                        progress["failed"] += 1
                _pipeline_progress(
                    "fetch",
                    f"Flux RSS : {futures[future]}",
                    completed,
                    len(tasks),
                )
        _pipeline_progress("storage", "Persistance des articles", 1, 3)
        stored = _persist_articles(articles)
        _pipeline_progress("storage", "Purge de la rétention", 2, 3)
        pruned = _prune_articles(config)
        _pipeline_progress("storage", "Recalcul des scores et tags", 3, 3)
        rescored = _refresh_scores(config)
        index_result, summary_result, telegram_result = _refresh_ai_outputs(errors)
        result = {
            "sources": len(tasks),
            "failed_sources": collection_state["progress"]["failed"],
            "articles": stored["stored"],
            "new": stored["new"],
            "duplicates": stored["duplicates"],
            "pruned": pruned,
            "rescored": rescored,
            "rag_index": index_result,
            "summary": summary_result,
            "telegram": telegram_result,
            "errors": errors,
        }
        _finish_run(run_id, "completed_with_errors" if errors else "completed", result)
        with state_lock:
            collection_state.update(running=False, finished_at=utcnow(), result=result)
        logger.info(
            "Collecte terminée : %d nouveaux, %d doublons, %d purgés, %d sources en échec",
            stored["new"],
            stored["duplicates"],
            pruned,
            result["failed_sources"],
        )
    except Exception as exc:
        _abort_run(run_id, exc)
