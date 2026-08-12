import math
from typing import List, Dict, Any
from backend.clustering import haversine_distance

class DisasterRoutingEngine:
    @staticmethod
    def generate_route(
        start_lat: float, 
        start_lng: float, 
        end_lat: float, 
        end_lng: float, 
        blocked_zones: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Generates a disaster-aware route from start to end points.
        Bypasses blocked/flooded hazard zones by generating detour waypoints.
        """
        waypoints = []
        num_steps = 10
        detour_applied = False
        blocked_zones_hit = []

        # Generate base line interpolation steps
        for i in range(num_steps + 1):
            t = i / float(num_steps)
            cur_lat = start_lat + (end_lat - start_lat) * t
            cur_lng = start_lng + (end_lng - start_lng) * t
            
            # Check if point falls inside any blocked zone
            is_blocked = False
            for zone in blocked_zones:
                dist = haversine_distance(cur_lat, cur_lng, zone["lat"], zone["lng"])
                radius = zone.get("radius_m", 300.0)
                if dist <= radius:
                    is_blocked = True
                    detour_applied = True
                    if zone.get("id") not in blocked_zones_hit:
                        blocked_zones_hit.append(zone.get("id"))
                    
                    # Detour vector perpendicular to path
                    dx = end_lng - start_lng
                    dy = end_lat - start_lat
                    # Perpendicular shift
                    offset = (radius + 150) / 111000.0  # Approx meters to deg lat
                    detour_lat = cur_lat + (-dx * 0.5)
                    detour_lng = cur_lng + (dy * 0.5)
                    waypoints.append([round(detour_lat, 6), round(detour_lng, 6)])
                    break

            if not is_blocked:
                waypoints.append([round(cur_lat, 6), round(cur_lng, 6)])

        # Calculate total route distance
        total_dist_m = 0.0
        for i in range(len(waypoints) - 1):
            total_dist_m += haversine_distance(
                waypoints[i][0], waypoints[i][1],
                waypoints[i+1][0], waypoints[i+1][1]
            )

        dist_km = round(total_dist_m / 1000.0, 2)
        # Average rescue vehicle speed: 25 km/h in disaster conditions
        eta_mins = round((dist_km / 25.0) * 60.0, 1)

        return {
            "waypoints": waypoints,
            "distance_km": dist_km,
            "eta_minutes": eta_mins,
            "detour_applied": detour_applied,
            "blocked_zones_avoided": len(blocked_zones_hit)
        }
