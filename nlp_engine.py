import re

# Known coordinates dictionary for Wayanad disaster area landmarks (Fallback Geocoder)
WAYANAD_LANDMARKS = {
    "meppadi": (11.5540, 76.1260),
    "chooralmala": (11.5365, 76.1685),
    "mundakkai": (11.5280, 76.1820),
    "punchirimattam": (11.5210, 76.1890),
    "kalpetta": (11.6090, 76.0829),
    "vythiri": (11.5520, 76.0400),
    "vellarmala": (11.5340, 76.1650),
    "wayanad bus stand": (11.6095, 76.0835),
    "sector 4": (11.5510, 76.1220),
    "meppadi high school": (11.5560, 76.1280),
    "chooralmala bridge": (11.5370, 76.1690),
    "mundakkai post office": (11.5275, 76.1815),
    "river bank colony": (11.5450, 76.1400)
}

# Standard center for Wayanad
DEFAULT_CENTER = (11.5540, 76.1260)

CRITICAL_KEYWORDS = [
    "drowning", "submerged", "sar ke upar", "sar tak", "roof", "chhat", "chhat pe", 
    "drowning", "marooned", "heavy flow", "bah gaya", "bah gaye", "unconscious", 
    "heart attack", "bleeding", "dhoom gaya", "landslide hit", "buried", "dab gaye",
    "critical", "dying", "no food 3 days", "hypothermia"
]

HIGH_KEYWORDS = [
    "trapped", "phasa", "phasi", "phase", "rising water", "pani badh raha", 
    "chest level", "gale tak", "gale tak pani", "injured", "ghayal", "fracture", 
    "infant alone", "bache", "elderly", "burzurg", "dadi", "pregnant", "garbhvati",
    "no electricity", "water inside", "ghar me pani"
]

MEDIUM_KEYWORDS = [
    "stranded", "road blocked", "road band", "need food", "khana chahiye", 
    "peene ka pani", "medicine needed", "dawai chahiye", "electricity cut", 
    "help needed", "madad chahiye"
]

VULNERABILITY_PATTERNS = {
    "elderly": [r"elderly", r"burzurg", r"old man", r"old woman", r"dadi", r"dada", r"baba", r"senior citizen"],
    "children": [r"child", r"children", r"bache", r"bazza", r"baby", r"infant", r"kid", r"kids"],
    "pregnant": [r"pregnant", r"garbhvati", r"expecting"],
    "disabled": [r"disabled", r"handicap", r"wheelchair", r"bedridden", r"cannot walk", r"chal nahi sakte"],
    "injured": [r"injured", r"ghayal", r"bleeding", r"fracture", r"hurt"]
}

class NLPEngine:
    @staticmethod
    def classify_severity(text: str) -> str:
        text_lower = text.lower()
        for kw in CRITICAL_KEYWORDS:
            if kw in text_lower:
                return "Critical"
        for kw in HIGH_KEYWORDS:
            if kw in text_lower:
                return "High"
        for kw in MEDIUM_KEYWORDS:
            if kw in text_lower:
                return "Medium"
        return "Low"

    @staticmethod
    def extract_people_count(text: str) -> int:
        text_lower = text.lower()
        # Look for numbers near keywords like people, log, family, members
        patterns = [
            r'(\d+)\s*(?:people|persons|log|bande|insan|bache|members|jan|family members)',
            r'(?:around|approx|total|trapped)\s*(\d+)',
            r'(\d+)\s*trapped',
            r'(\d+)\s*phase'
        ]
        for pat in patterns:
            match = re.search(pat, text_lower)
            if match:
                try:
                    count = int(match.group(1))
                    if 1 <= count <= 500:
                        return count
                except ValueError:
                    pass
        
        # Word numbers in Hindi/English
        word_num_map = {
            "one": 1, "ek": 1, "two": 2, "do": 2, "three": 3, "teen": 3, 
            "four": 4, "char": 4, "five": 5, "paanch": 5, "ten": 10, "das": 10,
            "fifteen": 15, "pandrah": 15, "twenty": 20, "bees": 20
        }
        for word, num in word_num_map.items():
            if re.search(r'\b' + word + r'\b', text_lower):
                return num
                
        if "family" in text_lower or "group" in text_lower:
            return 5
            
        return 1

    @staticmethod
    def extract_vulnerabilities(text: str) -> list[str]:
        text_lower = text.lower()
        found = []
        for v_type, patterns in VULNERABILITY_PATTERNS.items():
            for pat in patterns:
                if re.search(pat, text_lower):
                    found.append(v_type)
                    break
        return found

    @staticmethod
    def geocode_location(text: str, default_lat: float = None, default_lng: float = None) -> tuple[float, float, str]:
        text_lower = text.lower()
        for landmark, coords in WAYANAD_LANDMARKS.items():
            if landmark in text_lower:
                # Add small jitter to avoid exact overlay if missing specific point
                return coords[0], coords[1], landmark.title()
        
        # Fallback to provided default or central Wayanad
        if default_lat and default_lng:
            return default_lat, default_lng, "GPS Location"
        return DEFAULT_CENTER[0], DEFAULT_CENTER[1], "Wayanad Disaster Zone"

    @classmethod
    def process_sos(cls, raw_text: str, input_lat: float = None, input_lng: float = None) -> dict:
        severity = cls.classify_severity(raw_text)
        people_count = cls.extract_people_count(raw_text)
        vulnerabilities = cls.extract_vulnerabilities(raw_text)
        lat, lng, location_name = cls.geocode_location(raw_text, input_lat, input_lng)

        return {
            "raw_text": raw_text,
            "severity": severity,
            "people_count": people_count,
            "vulnerabilities": vulnerabilities,
            "vulnerable_flag": len(vulnerabilities) > 0,
            "lat": lat,
            "lng": lng,
            "location_name": location_name
        }
