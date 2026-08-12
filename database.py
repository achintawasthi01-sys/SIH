import time
import uuid
from typing import Dict, List, Any

# Initial Rescue Teams in Wayanad Region
INITIAL_TEAMS = [
    {
        "id": "team-ndrf-1",
        "name": "NDRF Battalion 4 (Boat & Search)",
        "capability": "Boat & Heavy Search",
        "capabilities": ["boat", "search", "medical"],
        "lat": 11.6050,
        "lng": 76.0880,
        "status": "Available", # Available, En Route, On Site
        "assigned_cluster_id": None
    },
    {
        "id": "team-sdrf-2",
        "name": "SDRF Kerala Unit 2 (Medical Response)",
        "capability": "Medical & Evacuation",
        "capabilities": ["medical", "evacuation"],
        "lat": 11.5600,
        "lng": 76.1200,
        "status": "Available",
        "assigned_cluster_id": None
    },
    {
        "id": "team-army-3",
        "name": "Indian Army Madras Sappers",
        "capability": "Bridge & Heavy Rescue",
        "capabilities": ["boat", "search", "bridge"],
        "lat": 11.5400,
        "lng": 76.0500,
        "status": "Available",
        "assigned_cluster_id": None
    },
    {
        "id": "team-police-4",
        "name": "Wayanad Police QRT",
        "capability": "Local Search & Rapid Assist",
        "capabilities": ["search", "logistics"],
        "lat": 11.6150,
        "lng": 76.0950,
        "status": "Available",
        "assigned_cluster_id": None
    }
]

# Initial Blocked Hazard Zones in Wayanad
INITIAL_BLOCKED_ZONES = [
    {
        "id": "block-chooralmala-bridge",
        "name": "Chooralmala Main Bridge Collapsed",
        "lat": 11.5370,
        "lng": 76.1690,
        "radius_m": 400.0,
        "reported_by": "District Police Patrol",
        "timestamp": time.time() - 3600
    },
    {
        "id": "block-meppadi-landslide",
        "name": "Meppadi Road Mudslide Blockade",
        "lat": 11.5510,
        "lng": 76.1250,
        "radius_m": 350.0,
        "reported_by": "SDRF Scout",
        "timestamp": time.time() - 1800
    }
]

class EmergencyDatabase:
    def __init__(self):
        self.incidents: Dict[str, Dict[str, Any]] = {}
        self.clusters: Dict[str, Dict[str, Any]] = {}
        self.rescue_teams: Dict[str, Dict[str, Any]] = {t["id"]: t.copy() for t in INITIAL_TEAMS}
        self.blocked_zones: List[Dict[str, Any]] = [b.copy() for b in INITIAL_BLOCKED_ZONES]
        self.routes: Dict[str, Dict[str, Any]] = {}

    def reset_to_initial(self):
        self.incidents.clear()
        self.clusters.clear()
        self.rescue_teams = {t["id"]: t.copy() for t in INITIAL_TEAMS}
        self.blocked_zones = [b.copy() for b in INITIAL_BLOCKED_ZONES]
        self.routes.clear()

    def add_sos_incident(self, sos_data: dict) -> dict:
        incident_id = f"sos-{uuid.uuid4().hex[:6]}"
        incident = {
            "id": incident_id,
            "raw_text": sos_data["raw_text"],
            "severity": sos_data["severity"],
            "people_count": sos_data["people_count"],
            "vulnerabilities": sos_data["vulnerabilities"],
            "vulnerable_flag": sos_data["vulnerable_flag"],
            "lat": sos_data["lat"],
            "lng": sos_data["lng"],
            "location_name": sos_data["location_name"],
            "cluster_id": None,
            "status": "Pending",
            "timestamp": time.time()
        }
        self.incidents[incident_id] = incident
        return incident

    def create_cluster(self, first_sos: dict, priority_score: float) -> dict:
        cluster_id = f"cluster-{uuid.uuid4().hex[:6]}"
        cluster = {
            "id": cluster_id,
            "zone_name": first_sos["location_name"],
            "primary_text": first_sos["raw_text"],
            "severity": first_sos["severity"],
            "priority_score": priority_score,
            "lat": first_sos["lat"],
            "lng": first_sos["lng"],
            "estimated_people": first_sos["people_count"],
            "vulnerabilities": first_sos["vulnerabilities"].copy(),
            "vulnerable_flag": first_sos["vulnerable_flag"],
            "incident_ids": [first_sos["id"]],
            "sos_count": 1,
            "status": "Pending", # Pending, Assigned, En Route, Resolved
            "assigned_team_id": None,
            "created_at": first_sos["timestamp"],
            "updated_at": time.time()
        }
        first_sos["cluster_id"] = cluster_id
        self.clusters[cluster_id] = cluster
        return cluster

    def get_all_clusters(self) -> List[dict]:
        # Return clusters sorted by priority score descending
        res = list(self.clusters.values())
        res.sort(key=lambda c: c["priority_score"], reverse=True)
        return res

    def get_all_teams(self) -> List[dict]:
        return list(self.rescue_teams.values())

    def get_all_blocked_zones(self) -> List[dict]:
        return self.blocked_zones

    def add_blocked_zone(self, lat: float, lng: float, name: str = "User Reported Road Block", radius_m: float = 350.0) -> dict:
        zone = {
            "id": f"block-{uuid.uuid4().hex[:6]}",
            "name": name,
            "lat": lat,
            "lng": lng,
            "radius_m": radius_m,
            "reported_by": "Command Operator",
            "timestamp": time.time()
        }
        self.blocked_zones.append(zone)
        return zone

    def assign_team_to_cluster(self, cluster_id: str, team_id: str) -> dict:
        if cluster_id not in self.clusters:
            raise ValueError("Cluster not found")
        if team_id not in self.rescue_teams:
            raise ValueError("Team not found")

        cluster = self.clusters[cluster_id]
        team = self.rescue_teams[team_id]

        cluster["status"] = "Assigned"
        cluster["assigned_team_id"] = team_id
        cluster["updated_at"] = time.time()

        team["status"] = "En Route"
        team["assigned_cluster_id"] = cluster_id

        return {"cluster": cluster, "team": team}

db = EmergencyDatabase()
