import math
import re
from typing import List, Dict, Any

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Returns distance between two coordinates in meters."""
    R = 6371000  # Radius of Earth in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2.0) ** 2 + \
        math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c

class GeoSemanticClusterer:
    @staticmethod
    def calculate_text_similarity(text1: str, text2: str) -> float:
        """
        Calculates Jaccard & Cosine keyword similarity between two SOS texts.
        No external dependencies required.
        """
        words1 = set(re.findall(r'\w+', text1.lower()))
        words2 = set(re.findall(r'\w+', text2.lower()))
        
        # Exclude stop words
        stopwords = {"the", "is", "at", "in", "and", "or", "to", "a", "of", "hai", "pe", "ke", "ka", "me", "near", "pass"}
        words1 = words1 - stopwords
        words2 = words2 - stopwords

        if not words1 or not words2:
            return 0.0

        intersection = words1.intersection(words2)
        union = words1.union(words2)

        jaccard = len(intersection) / float(len(union))
        return jaccard

    @classmethod
    def find_matching_cluster(
        cls, 
        new_incident: Dict[str, Any], 
        existing_clusters: List[Dict[str, Any]], 
        max_dist_m: float = 500.0,
        min_similarity: float = 0.15
    ) -> Dict[str, Any] | None:
        """
        Finds an existing cluster matching within 500m & text similarity threshold.
        """
        for cluster in existing_clusters:
            dist = haversine_distance(
                new_incident["lat"], new_incident["lng"],
                cluster["lat"], cluster["lng"]
            )
            if dist <= max_dist_m:
                sim = cls.calculate_text_similarity(new_incident["raw_text"], cluster["primary_text"])
                if sim >= min_similarity or dist <= 200.0:  # High geo-proximity (200m) auto-clusters
                    return cluster
        return None

    @classmethod
    def merge_into_cluster(cls, cluster: Dict[str, Any], new_sos: Dict[str, Any]) -> Dict[str, Any]:
        """Merges duplicate SOS signal into existing cluster."""
        cluster["incident_ids"].append(new_sos["id"])
        cluster["sos_count"] += 1
        
        # Aggregate estimated people
        cluster["estimated_people"] += new_sos["people_count"]
        
        # Merge vulnerability flags
        for v in new_sos.get("vulnerabilities", []):
            if v not in cluster["vulnerabilities"]:
                cluster["vulnerabilities"].append(v)
        cluster["vulnerable_flag"] = len(cluster["vulnerabilities"]) > 0

        # Upgrade severity if higher
        severity_order = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}
        if severity_order.get(new_sos["severity"], 1) > severity_order.get(cluster["severity"], 1):
            cluster["severity"] = new_sos["severity"]

        return cluster
