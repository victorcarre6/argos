from __future__ import annotations

import json
import logging
import threading
from typing import Any, Callable

from flask import Blueprint, jsonify, request

from feeds.collection import collect, resolve
from system.settings import utcnow
from system.state import collection_state, empty_job_state, state_lock

blueprint = Blueprint("fetch", __name__)


def _start_job(
    target: Callable[..., None], args: tuple[Any, ...], stage: str, label: str
) -> Any:
    """Start target in a worker unless a collection job already runs; return the job state."""

    with state_lock:
        if not collection_state["running"]:
            collection_state.update(
                running=True,
                started_at=utcnow(),
                finished_at=None,
                result=None,
                error=None,
                progress={
                    "stage": stage,
                    "label": label,
                    "percent": 0,
                    "completed": 0,
                    "total": 0,
                    "failed": 0,
                },
            )
            try:
                threading.Thread(target=target, args=args, daemon=True).start()
            except (RuntimeError, OSError) as exc:
                logging.getLogger("collect").exception(
                    "Impossible de lancer la collecte"
                )
                collection_state.update(empty_job_state())
                collection_state.update(finished_at=utcnow(), error=str(exc))
                return jsonify(collection_state), 500
        status = 202 if collection_state["running"] else 200
        return jsonify(collection_state), status


@blueprint.route("/api/refresh", methods=["GET", "POST"])
def collection() -> Any:
    if request.method == "POST":
        trigger = request.args.get("trigger", "manual")
        if trigger not in {"manual", "systemd"}:
            trigger = "manual"
        return _start_job(collect, (trigger,), "fetch", "Préparation de la collecte")
    with state_lock:
        status = 202 if collection_state["running"] else 200
        return jsonify(collection_state), status


@blueprint.post("/api/collection/resolve")
def resolve_outputs() -> Any:
    return _start_job(resolve, (), "embedding", "Reprise des sorties IA")


@blueprint.get("/api/collection/runs")
def collection_runs() -> Any:
    from feeds.database import connect

    limit = max(1, min(request.args.get("limit", default=10, type=int), 50))
    with connect() as connection:
        rows = connection.execute(
            """SELECT id,trigger,started_at,finished_at,status,result_json,error
            FROM collection_runs ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return jsonify(
        runs=[
            {
                **dict(row),
                "result": (
                    json.loads(row["result_json"]) if row["result_json"] else None
                ),
            }
            for row in rows
        ]
    )
