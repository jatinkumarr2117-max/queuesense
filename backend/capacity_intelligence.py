"""Operational capacity analytics and isolated queue scenario simulation.

This module intentionally does not read or write clinical priority decisions.
All forecasts are operational estimates and expose their data limitations.
"""
from collections import defaultdict
from datetime import datetime, timezone
from statistics import median, pstdev
import math

from fastapi import HTTPException

from db import connect


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


def _service_samples(rows):
    samples = []
    for row in rows:
        start = _parse_time(row["called_at"])
        end = _parse_time(row["finished_at"])
        if start and end:
            minutes = (end - start).total_seconds() / 60
            if 0.5 <= minutes <= 240:
                samples.append(minutes)
    return samples



def _experimental_ml_wait(waiting, counters, priority_share, service_time):
    """Return an optional synthetic LightGBM estimate; never block capacity metrics."""
    if waiting > 200 or counters > 10:
        return None
    try:
        from ml.predict import predict_wait
        current = datetime.now()
        return predict_wait(
            current.hour, current.weekday(), waiting, counters,
            priority_share, service_time
        )
    except Exception:
        # The backend remains fully usable if optional ML dependencies/artifact
        # are unavailable or incompatible in a local environment.
        return None


def capacity_snapshot(venue_id):
    """Return aggregate operational metrics without patient identifiers."""
    with connect() as c:
        venue = c.execute(
            "SELECT id, name, counters, avg_service, delay_min, status FROM venues WHERE id=?",
            (venue_id,),
        ).fetchone()
        if not venue:
            raise HTTPException(404, "Venue not found")

        queue_rows = c.execute(
            """
            SELECT t.status, t.joined_at, t.called_at, t.priority,
                   COALESCE((
                     SELECT a.department FROM clinical_assessments a
                     WHERE a.token_id=t.id
                     ORDER BY a.created_at DESC LIMIT 1
                   ), 'Unassigned') AS department
            FROM tokens t
            WHERE t.venue_id=? AND t.status IN ('waiting', 'serving')
            """,
            (venue_id,),
        ).fetchall()
        completed_rows = c.execute(
            """
            SELECT called_at, finished_at FROM tokens
            WHERE venue_id=? AND status='done' AND called_at IS NOT NULL
              AND finished_at IS NOT NULL
            ORDER BY finished_at DESC LIMIT 200
            """,
            (venue_id,),
        ).fetchall()

    waiting_by_department = defaultdict(int)
    serving_by_department = defaultdict(int)
    for row in queue_rows:
        if row["status"] == "waiting":
            waiting_by_department[row["department"]] += 1
        else:
            serving_by_department[row["department"]] += 1

    waiting = sum(waiting_by_department.values())
    serving = sum(serving_by_department.values())
    counters = max(1, int(venue["counters"] or 1))
    priority_count = sum(
        1 for row in queue_rows
        if row["status"] == "waiting" and int(row["priority"] or 0) > 0
    )
    priority_share = priority_count / max(1, waiting)
    global_samples = _service_samples(completed_rows)
    venue_fallback = max(1.0, float(venue["avg_service"] or 5))
    global_service = median(global_samples) if len(global_samples) >= 3 else venue_fallback
    experimental_ml_wait = _experimental_ml_wait(
        waiting, counters, priority_share, global_service
    )

    departments = []
    for department in sorted(set(waiting_by_department) | set(serving_by_department)):
        backlog = waiting_by_department[department]
        in_service = serving_by_department[department]
        eta = max(0, round(backlog * global_service / counters + int(venue["delay_min"] or 0)))
        spread = pstdev(global_samples) if len(global_samples) >= 3 else global_service * 0.35
        margin = max(2, math.ceil(1.28 * spread * math.sqrt(max(1, backlog)) / counters))
        departments.append({
            "department": department,
            "waiting": backlog,
            "serving": in_service,
            "estimated_wait_min": eta,
            "wait_range_min": [max(0, eta - margin), eta + margin],
            "sample_count": len(global_samples),
            "estimate_basis": "recent_observed_service_times" if len(global_samples) >= 3 else "venue_configured_fallback",
            "confidence": "moderate" if len(global_samples) >= 10 else "low",
        })

    utilization = round(min(100, serving / counters * 100), 1)
    alerts = []
    if serving >= counters:
        alerts.append({
            "level": "warning",
            "code": "ALL_COUNTERS_BUSY",
            "message": "All configured counters are currently serving patients.",
        })
    if waiting >= counters * 5:
        alerts.append({
            "level": "warning",
            "code": "QUEUE_BACKLOG",
            "message": "Waiting workload is at least five patients per configured counter.",
        })
    if int(venue["delay_min"] or 0) >= 30:
        alerts.append({
            "level": "info",
            "code": "RECORDED_DELAY",
            "message": "A venue delay of 30 minutes or more is currently configured.",
        })

    return {
        "venue_id": venue_id,
        "venue_name": venue["name"],
        "venue_status": venue["status"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "waiting": waiting,
        "serving": serving,
        "configured_counters": counters,
        "busy_counters_estimate": min(serving, counters),
        "counter_utilization_pct": utilization,
        "average_service_min": round(global_service, 1),
        "service_sample_count": len(global_samples),
        "experimental_ml_wait_min": experimental_ml_wait,
        "experimental_ml_wait_notice": (
            "Optional LightGBM estimate trained on synthetic queue simulations. "
            "It is experimental, may be unavailable, and is not a validated patient ETA."
        ),
        "departments": departments,
        "alerts": alerts,
        "forecast_disclaimer": (
            "Operational planning estimate only. It is not a clinical priority, "
            "not a guaranteed appointment time, and may be inaccurate when arrivals or staffing change."
        ),
    }


def simulate_capacity(
    venue_id,
    horizon_minutes,
    counters,
    avg_service_min,
    arrival_rate_per_hour,
    surge_factor,
    break_minutes,
):
    """Pure scenario calculation: no tokens, venue settings, or database rows are changed."""
    with connect() as c:
        venue = c.execute(
            "SELECT id, name FROM venues WHERE id=?",
            (venue_id,),
        ).fetchone()
        if not venue:
            raise HTTPException(404, "Venue not found")
        current_waiting = c.execute(
            "SELECT COUNT(*) AS n FROM tokens WHERE venue_id=? AND status='waiting'",
            (venue_id,),
        ).fetchone()["n"]
        current_serving = c.execute(
            "SELECT COUNT(*) AS n FROM tokens WHERE venue_id=? AND status='serving'",
            (venue_id,),
        ).fetchone()["n"]

    available_minutes = max(0, horizon_minutes - break_minutes)
    projected_arrivals = arrival_rate_per_hour * surge_factor * horizon_minutes / 60
    demand = current_waiting + current_serving + projected_arrivals
    service_capacity = counters * available_minutes / avg_service_min
    projected_served = min(demand, service_capacity)
    projected_backlog = max(0, math.ceil(demand - projected_served))
    utilization = (
        round(min(100, demand / service_capacity * 100), 1)
        if service_capacity > 0 else (100.0 if demand > 0 else 0.0)
    )
    projected_wait = round(projected_backlog * avg_service_min / max(1, counters), 1)

    return {
        "venue_id": venue_id,
        "venue_name": venue["name"],
        "simulation_only": True,
        "live_queue_modified": False,
        "horizon_minutes": horizon_minutes,
        "assumptions": {
            "starting_waiting": current_waiting,
            "starting_serving": current_serving,
            "counters": counters,
            "average_service_min": avg_service_min,
            "arrival_rate_per_hour": arrival_rate_per_hour,
            "surge_factor": surge_factor,
            "break_minutes": break_minutes,
        },
        "projected_arrivals": round(projected_arrivals, 1),
        "estimated_service_capacity": round(service_capacity, 1),
        "projected_served": round(projected_served, 1),
        "projected_backlog": projected_backlog,
        "projected_utilization_pct": utilization,
        "projected_wait_after_horizon_min": projected_wait,
        "disclaimer": (
            "Illustrative fluid-queue scenario, not a validated forecast. "
            "Assumes evenly distributed arrivals and constant average service time; "
            "does not model clinical priority, patient acuity, or individual behaviour."
        ),
    }
