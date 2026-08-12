import asyncio
import os
import time
from typing import List
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.nlp_engine import NLPEngine
from backend.clustering import GeoSemanticClusterer, haversine_distance
from backend.priority_engine import PriorityEngine
from backend.routing_engine import DisasterRoutingEngine
from backend.database import db
from backend.simulator import WAYANAD_SIMULATION_SOS

app = FastAPI(title="FloodOps Emergency API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass

manager = ConnectionManager()

# Pydantic Schemas
class SOSInput(BaseModel):
    raw_text: str
    lat: float | None = None
    lng: float | None = None

class BlockedRoadInput(BaseModel):
    lat: float
    lng: float
    name: str = "User Reported Road Blockage"
    radius_m: float = 350.0

class AssignInput(BaseModel):
    team_id: str

async def process_and_ingest_sos(raw_text: str, lat: float = None, lng: float = None) -> dict:
    nlp_res = NLPEngine.process_sos(raw_text, lat, lng)
    sos_record = db.add_sos_incident(nlp_res)

    existing_clusters = db.get_all_clusters()
    matching_cluster = GeoSemanticClusterer.find_matching_cluster(nlp_res, existing_clusters)

    if matching_cluster:
        updated_cluster = GeoSemanticClusterer.merge_into_cluster(matching_cluster, sos_record)
        sos_record["cluster_id"] = updated_cluster["id"]
        
        elapsed_mins = (time.time() - updated_cluster["created_at"]) / 60.0
        new_score = PriorityEngine.calculate_priority_score(
            severity=updated_cluster["severity"],
            people_count=updated_cluster["estimated_people"],
            vulnerabilities=updated_cluster["vulnerabilities"],
            minutes_elapsed=elapsed_mins,
            sos_count=updated_cluster["sos_count"]
        )
        updated_cluster["priority_score"] = new_score
        target_cluster = updated_cluster
        event_type = "CLUSTER_UPDATED"
    else:
        priority_score = PriorityEngine.calculate_priority_score(
            severity=nlp_res["severity"],
            people_count=nlp_res["people_count"],
            vulnerabilities=nlp_res["vulnerabilities"],
            minutes_elapsed=0.0,
            sos_count=1
        )
        target_cluster = db.create_cluster(sos_record, priority_score)
        event_type = "NEW_CLUSTER"

    await manager.broadcast({
        "event": event_type,
        "cluster": target_cluster,
        "sos": sos_record,
        "all_clusters": db.get_all_clusters()
    })

    return target_cluster

# Serve Root Command Dashboard HTML
@app.get("/")
def read_root():
    index_file = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"status": "online", "system": "FloodOps AI Command Engine"}

@app.post("/api/sos")
async def post_sos(payload: SOSInput):
    cluster = await process_and_ingest_sos(payload.raw_text, payload.lat, payload.lng)
    return {"status": "success", "cluster": cluster}

@app.get("/api/incidents")
def get_incidents():
    return db.get_all_clusters()

@app.get("/api/teams")
def get_teams():
    return db.get_all_teams()

@app.get("/api/blocked-roads")
def get_blocked_roads():
    return db.get_all_blocked_zones()

@app.post("/api/blocked-road")
async def add_blocked_road(payload: BlockedRoadInput):
    zone = db.add_blocked_zone(payload.lat, payload.lng, payload.name, payload.radius_m)
    await manager.broadcast({
        "event": "BLOCKED_ROAD_ADDED",
        "zone": zone,
        "all_blocked": db.get_all_blocked_zones()
    })
    return {"status": "success", "zone": zone}

@app.get("/api/allocations/suggest/{cluster_id}")
def suggest_team_allocation(cluster_id: str):
    clusters = {c["id"]: c for c in db.get_all_clusters()}
    if cluster_id not in clusters:
        raise HTTPException(status_code=404, detail="Cluster not found")
    
    cluster = clusters[cluster_id]
    teams = db.get_all_teams()
    
    suggestions = []
    for team in teams:
        if team["status"] != "Available":
            continue
        dist_m = haversine_distance(cluster["lat"], cluster["lng"], team["lat"], team["lng"])
        dist_km = round(dist_m / 1000.0, 2)
        
        capability_score = 30.0
        if "boat" in team["capabilities"] and cluster["severity"] in ["Critical", "High"]:
            capability_score += 40.0
        if "medical" in team["capabilities"] and cluster["vulnerable_flag"]:
            capability_score += 30.0
            
        proximity_score = max(0.0, 100.0 - (dist_km * 5.0))
        match_score = round((proximity_score * 0.5) + (capability_score * 0.5), 1)
        
        suggestions.append({
            "team": team,
            "distance_km": dist_km,
            "match_score": match_score
        })
        
    suggestions.sort(key=lambda x: x["match_score"], reverse=True)
    return suggestions

@app.post("/api/incidents/{cluster_id}/assign")
async def assign_team(cluster_id: str, payload: AssignInput):
    res = db.assign_team_to_cluster(cluster_id, payload.team_id)
    
    cluster = res["cluster"]
    team = res["team"]
    blocked = db.get_all_blocked_zones()
    route_info = DisasterRoutingEngine.generate_route(
        team["lat"], team["lng"],
        cluster["lat"], cluster["lng"],
        blocked
    )
    
    res["route"] = route_info
    
    await manager.broadcast({
        "event": "TEAM_ASSIGNED",
        "assignment": res,
        "all_clusters": db.get_all_clusters(),
        "all_teams": db.get_all_teams()
    })
    return res

@app.get("/api/route/{team_id}/{cluster_id}")
def get_route(team_id: str, cluster_id: str):
    teams = {t["id"]: t for t in db.get_all_teams()}
    clusters = {c["id"]: c for c in db.get_all_clusters()}
    if team_id not in teams or cluster_id not in clusters:
        raise HTTPException(status_code=404, detail="Entity not found")
        
    team = teams[team_id]
    cluster = clusters[cluster_id]
    blocked = db.get_all_blocked_zones()
    
    return DisasterRoutingEngine.generate_route(
        team["lat"], team["lng"],
        cluster["lat"], cluster["lng"],
        blocked
    )

@app.post("/api/simulator/reset")
async def reset_simulation():
    db.reset_to_initial()
    await manager.broadcast({
        "event": "SIMULATION_RESET",
        "all_clusters": [],
        "all_teams": db.get_all_teams(),
        "all_blocked": db.get_all_blocked_zones()
    })
    return {"status": "reset_complete"}

@app.post("/api/simulator/step/{index}")
async def step_simulation(index: int):
    if 0 <= index < len(WAYANAD_SIMULATION_SOS):
        sos_item = WAYANAD_SIMULATION_SOS[index]
        cluster = await process_and_ingest_sos(
            sos_item["raw_text"], 
            sos_item["input_lat"], 
            sos_item["input_lng"]
        )
        return {"status": "success", "cluster": cluster, "index": index}
    return {"status": "completed"}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
