from __future__ import annotations

import asyncio
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


ROOT = Path(__file__).parent
app = FastAPI(title="FloodOps Command Intelligence", version="0.1.0")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


LANDMARKS = {
    "wayanad bus stand": (11.6854, 76.1320, "Wayanad Bus Stand"),
    "kalpetta": (11.6080, 76.0830, "Kalpetta"),
    "meppadi": (11.5540, 76.1220, "Meppadi"),
    "sulthan bathery": (11.6643, 76.2570, "Sulthan Bathery"),
    "vythiri": (11.5500, 76.0400, "Vythiri"),
    "mananthavady": (11.8000, 76.0000, "Mananthavady"),
}

DEMO_SOS = [
    ("35 people trapped near Meppadi bridge, water rising fast. 4 elderly and 2 children.", "critical", "meppadi"),
    ("Meppadi bridge ke paas 30 log phanse hue hain, rescue boat bhejo!", "critical", "meppadi"),
    ("Urgent: families trapped near Meppadi bridge, including an elderly woman.", "critical", "meppadi"),
    ("Please help, flood water has entered 12 houses near Kalpetta bus stand.", "high", "kalpetta"),
    ("Kalpetta bus stand ke paas paani gharon mein aa gaya hai, 12 log help chahiye.", "high", "kalpetta"),
    ("Road blocked near Vythiri. One injured person needs medical assistance.", "high", "vythiri"),
    ("Vythiri mein road band hai, ek injured aadmi ko hospital le jaana hai.", "high", "vythiri"),
    ("Waterlogging near Wayanad bus stand. 6 people waiting on the roof.", "medium", "wayanad bus stand"),
    ("Need supplies near Sulthan Bathery, 8 people safe but stranded.", "medium", "sulthan bathery"),
    ("Sulthan Bathery ke paas 8 log stranded hain, food and water required.", "medium", "sulthan bathery"),
    ("Small water rise near Mananthavady, family is safe for now.", "low", "mananthavady"),
    ("Mananthavady area mein paani badh raha hai, 3 log safe hain.", "low", "mananthavady"),
    ("Emergency! Two children and grandmother stuck on first floor near Meppadi.", "critical", "meppadi"),
    ("Kalpetta: bridge access is difficult, 5 residents need evacuation.", "high", "kalpetta"),
    ("Medical team requested near Vythiri for a pregnant woman.", "critical", "vythiri"),
]


def base_teams() -> list[dict[str, Any]]:
    return [
        {"id": "team_alpha", "name": "Team Alpha", "capabilities": ["boat", "medical"], "lat": 11.635, "lng": 76.108, "status": "available", "incident_id": None, "last_seen": now_iso()},
        {"id": "team_bravo", "name": "Team Bravo", "capabilities": ["search", "evacuation"], "lat": 11.720, "lng": 76.145, "status": "available", "incident_id": None, "last_seen": now_iso()},
        {"id": "team_charlie", "name": "Team Charlie", "capabilities": ["medical"], "lat": 11.572, "lng": 76.090, "status": "on_site", "incident_id": "seed_01", "last_seen": now_iso()},
        {"id": "team_delta", "name": "Team Delta", "capabilities": ["boat", "search"], "lat": 11.664, "lng": 76.210, "status": "available", "incident_id": None, "last_seen": now_iso()},
    ]


state: dict[str, Any] = {"incidents": [], "teams": base_teams(), "blocked_zones": [], "routes": {}, "activity": []}
clients: set[WebSocket] = set()
replay_task: asyncio.Task | None = None


def reset_state() -> None:
    state["incidents"] = []
    state["teams"] = base_teams()
    state["blocked_zones"] = []
    state["routes"] = {}
    state["activity"] = []


def log_activity(message: str, kind: str = "info") -> dict[str, str]:
    event = {"id": new_id("event"), "message": message, "kind": kind, "timestamp": now_iso()}
    state["activity"].insert(0, event)
    state["activity"] = state["activity"][:24]
    return event


async def broadcast(event: dict[str, Any]) -> None:
    dead = []
    for client in clients:
        try:
            await client.send_json(event)
        except Exception:
            dead.append(client)
    for client in dead:
        clients.discard(client)


def find_location(text: str, supplied: tuple[float, float] | None = None) -> dict[str, Any]:
    lowered = text.lower()
    if supplied:
        return {"lat": supplied[0], "lng": supplied[1], "label": "Manual GPS location", "confidence": 1.0}
    for key, (lat, lng, label) in LANDMARKS.items():
        if key in lowered:
            return {"lat": lat, "lng": lng, "label": label, "confidence": 0.92}
    return {"lat": 11.650, "lng": 76.130, "label": "Wayanad district", "confidence": 0.52}


def parse_people(text: str) -> int:
    match = re.search(r"\b(\d{1,3})\s*(?:people|person|log|logo|famil(?:y|ies)|residents?|members?)\b", text.lower())
    if match:
        return int(match.group(1))
    return 1 if any(word in text.lower() for word in ["woman", "man", "person", "aadmi", "mahila"]) else 0


def analyse_sos(text: str, supplied: tuple[float, float] | None = None) -> dict[str, Any]:
    lowered = text.lower()
    critical = ["critical", "emergency", "urgent", "trapped", "phansa", "phans", "pregnant", "pregnancy", "children", "elderly", "injured", "rescue boat"]
    high = ["blocked", "band", "evacuat", "rising fast", "ghar", "hospital", "medical", "help"]
    vulnerable_terms = {"elderly": ["elderly", "grandmother", "old woman", "buzurg", "dadi", "nani"], "children": ["children", "child", "kids", "bachche", "bache"], "pregnant": ["pregnant", "pregnancy"], "injured": ["injured", "घायल"]}
    vuln_type = next((label for label, terms in vulnerable_terms.items() if any(term in lowered for term in terms)), None)
    severity = "critical" if any(term in lowered for term in critical) else "high" if any(term in lowered for term in high) else "medium" if any(term in lowered for term in ["water", "flood", "stranded", "supplies", "paani"]) else "low"
    people = parse_people(text)
    score = {"critical": 62, "high": 42, "medium": 24, "low": 10}[severity]
    score += min(people * 1.25, 25)
    if vuln_type:
        score += 13
    return {
        "language": "hinglish" if re.search(r"\b(ke|paas|mein|log|paani|phansa|bhejo|chahiye|hai)\b", lowered) else "english",
        "severity": severity,
        "people_count": max(people, 1),
        "vulnerable": bool(vuln_type),
        "vulnerability_type": vuln_type,
        "priority_score": min(round(score), 100),
        "location": find_location(text, supplied),
    }


def distance_km(a_lat: float, a_lng: float, b_lat: float, b_lng: float) -> float:
    lat_km = (a_lat - b_lat) * 111
    lng_km = (a_lng - b_lng) * 103
    return math.sqrt(lat_km * lat_km + lng_km * lng_km)


def recommend_team(incident: dict[str, Any]) -> dict[str, Any] | None:
    required = "medical" if incident["vulnerable"] or incident["severity"] == "critical" else "boat" if incident["people_count"] >= 10 else "search"
    candidates = [team for team in state["teams"] if team["status"] == "available" and required in team["capabilities"]]
    if not candidates:
        candidates = [team for team in state["teams"] if team["status"] == "available"]
    if not candidates:
        return None
    ranked = sorted(candidates, key=lambda team: distance_km(team["lat"], team["lng"], incident["lat"], incident["lng"]))
    choice = ranked[0]
    return {"team_id": choice["id"], "team_name": choice["name"], "distance_km": round(distance_km(choice["lat"], choice["lng"], incident["lat"], incident["lng"]), 1), "reason": f"Nearest available team with {required} capability"}


def route_for(team: dict[str, Any], incident: dict[str, Any]) -> list[list[float]]:
    # The demo route is deliberately deterministic. A production adapter can replace
    # this with OSRM while retaining the same route payload for the frontend.
    mid_lat = (team["lat"] + incident["lat"]) / 2 + (0.008 if state["blocked_zones"] else 0)
    mid_lng = (team["lng"] + incident["lng"]) / 2 - (0.010 if state["blocked_zones"] else 0)
    return [[team["lat"], team["lng"]], [mid_lat, mid_lng], [incident["lat"], incident["lng"]]]


def serialize_state() -> dict[str, Any]:
    incidents = sorted(state["incidents"], key=lambda item: item["priority_score"], reverse=True)
    return {"incidents": incidents, "teams": state["teams"], "blocked_zones": state["blocked_zones"], "routes": state["routes"], "activity": state["activity"], "replay_active": replay_task is not None and not replay_task.done()}


class SOSRequest(BaseModel):
    text: str = Field(min_length=5, max_length=500)
    lat: float | None = None
    lng: float | None = None
    source: str = "command_portal"


class BlockedZoneRequest(BaseModel):
    name: str = "Reported road blockage"
    lat: float
    lng: float
    radius_m: int = 250


class LocationRequest(BaseModel):
    lat: float
    lng: float


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "floodops"}


@app.get("/api/state")
async def get_state() -> dict[str, Any]:
    return serialize_state()


@app.post("/api/sos")
async def create_sos(payload: SOSRequest) -> dict[str, Any]:
    analysis = analyse_sos(payload.text, (payload.lat, payload.lng) if payload.lat is not None and payload.lng is not None else None)
    location = analysis.pop("location")
    incident = {"id": new_id("inc"), "raw_text": payload.text, "source": payload.source, "created_at": now_iso(), "status": "pending", "cluster_size": 1, "team_id": None, "lat": location["lat"], "lng": location["lng"], "location_label": location["label"], "location_confidence": location["confidence"], **analysis}
    # Lightweight duplicate detection: nearby active incidents with the same severity
    # are merged for the demo, preserving the raw SOS as an evidence count.
    duplicate = next((item for item in state["incidents"] if item["status"] != "resolved" and distance_km(item["lat"], item["lng"], incident["lat"], incident["lng"]) < 0.5 and item["severity"] == incident["severity"]), None)
    if duplicate:
        duplicate["cluster_size"] += 1
        duplicate["people_count"] += incident["people_count"]
        duplicate["priority_score"] = min(100, duplicate["priority_score"] + 3 + (5 if incident["vulnerable"] else 0))
        duplicate["vulnerable"] = duplicate["vulnerable"] or incident["vulnerable"]
        event = log_activity(f"Duplicate SOS clustered into {duplicate['location_label']}", "cluster")
        await broadcast({"type": "state", "state": serialize_state(), "event": event})
        return duplicate
    state["incidents"].append(incident)
    event = log_activity(f"New {incident['severity'].upper()} SOS triaged near {incident['location_label']}", "critical" if incident["severity"] == "critical" else "info")
    await broadcast({"type": "state", "state": serialize_state(), "event": event})
    return incident


@app.post("/api/incidents/{incident_id}/assign")
async def assign_incident(incident_id: str) -> dict[str, Any]:
    incident = next((item for item in state["incidents"] if item["id"] == incident_id), None)
    if not incident:
        raise HTTPException(404, "Incident not found")
    recommendation = recommend_team(incident)
    if not recommendation:
        raise HTTPException(409, "No available capable team")
    team = next(item for item in state["teams"] if item["id"] == recommendation["team_id"])
    team["status"] = "en_route"
    team["incident_id"] = incident_id
    incident["status"] = "assigned"
    incident["team_id"] = team["id"]
    state["routes"][incident_id] = route_for(team, incident)
    event = log_activity(f"{team['name']} assigned to {incident['location_label']} · {recommendation['distance_km']} km", "assign")
    await broadcast({"type": "state", "state": serialize_state(), "event": event})
    return {"incident": incident, "team": team, "recommendation": recommendation, "route": state["routes"][incident_id]}


@app.post("/api/incidents/{incident_id}/resolve")
async def resolve_incident(incident_id: str) -> dict[str, Any]:
    incident = next((item for item in state["incidents"] if item["id"] == incident_id), None)
    if not incident:
        raise HTTPException(404, "Incident not found")
    incident["status"] = "resolved"
    if incident["team_id"]:
        team = next((item for item in state["teams"] if item["id"] == incident["team_id"]), None)
        if team:
            team["status"] = "available"
            team["incident_id"] = None
    event = log_activity(f"Incident at {incident['location_label']} marked resolved", "resolve")
    await broadcast({"type": "state", "state": serialize_state(), "event": event})
    return incident


@app.post("/api/blocked-zones")
async def add_blocked_zone(payload: BlockedZoneRequest) -> dict[str, Any]:
    zone = {"id": new_id("block"), "name": payload.name, "lat": payload.lat, "lng": payload.lng, "radius_m": payload.radius_m, "created_at": now_iso()}
    state["blocked_zones"].append(zone)
    for incident in state["incidents"]:
        if incident["team_id"]:
            team = next((item for item in state["teams"] if item["id"] == incident["team_id"]), None)
            if team:
                state["routes"][incident["id"]] = route_for(team, incident)
    event = log_activity("Road blockage reported · routes recalculated", "warning")
    await broadcast({"type": "state", "state": serialize_state(), "event": event})
    return zone


@app.post("/api/teams/{team_id}/location")
async def update_team_location(team_id: str, payload: LocationRequest) -> dict[str, Any]:
    team = next((item for item in state["teams"] if item["id"] == team_id), None)
    if not team:
        raise HTTPException(404, "Team not found")
    team.update({"lat": payload.lat, "lng": payload.lng, "last_seen": now_iso()})
    if team["incident_id"]:
        state["routes"][team["incident_id"]] = route_for(team, next(item for item in state["incidents"] if item["id"] == team["incident_id"]))
    await broadcast({"type": "state", "state": serialize_state(), "event": None})
    return team


async def replay() -> None:
    reset_state()
    log_activity("Wayanad scenario loaded · awaiting replay", "info")
    await broadcast({"type": "state", "state": serialize_state(), "event": None})
    for text_value, _, _ in DEMO_SOS:
        await asyncio.sleep(0.65)
        await create_sos(SOSRequest(text=text_value, source="replay_simulator"))


@app.post("/api/simulator/replay")
async def start_replay() -> dict[str, str]:
    global replay_task
    if replay_task and not replay_task.done():
        return {"status": "already_running"}
    replay_task = asyncio.create_task(replay())
    return {"status": "started"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    clients.add(websocket)
    await websocket.send_json({"type": "state", "state": serialize_state(), "event": None})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        clients.discard(websocket)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
