class PriorityEngine:
    @staticmethod
    def calculate_priority_score(
        severity: str,
        people_count: int,
        vulnerabilities: list[str],
        minutes_elapsed: float = 0.0,
        sos_count: int = 1
    ) -> float:
        """
        Calculates Priority Score (0-100) using weighted formula.
        """
        # 1. Severity Score (Max 25)
        severity_map = {
            "Critical": 25.0,
            "High": 18.0,
            "Medium": 10.0,
            "Low": 5.0
        }
        severity_score = severity_map.get(severity, 5.0)

        # 2. People Count Score (Max 35)
        people_score = min(35.0, people_count * 2.5)

        # 3. Vulnerability Score (Max 25)
        vuln_score = 0.0
        if vulnerabilities:
            vuln_score = 15.0 + min(10.0, (len(vulnerabilities) - 1) * 5.0)

        # 4. Duplicate Density / Volume Bonus (Max 10)
        volume_bonus = min(10.0, (sos_count - 1) * 2.5)

        # 5. Time Escalation Score (Max 15)
        # +2 points every 5 minutes waiting
        time_score = min(15.0, (minutes_elapsed / 5.0) * 2.0)

        raw_total = severity_score + people_score + vuln_score + volume_bonus + time_score
        return round(min(100.0, max(0.0, raw_total)), 1)
