"""Transparent rule-based risk score. Weights are design assumptions, NOT validated hydrology."""
def clamp(x): return max(0.0, min(100.0, x))

def risk_score(rain_mm_hr, accum_mm, elevation_m, drain_capacity_pct, past_incidents):
    P = clamp(rain_mm_hr)                 # 100 mm/hr = 100
    A = clamp(accum_mm / 3)               # 300 mm = 100
    E = clamp((50 - elevation_m) * 2)     # 0 m = 100, 50 m+ = 0
    D = clamp(100 - drain_capacity_pct)
    H = clamp(past_incidents * 20)        # 5+ incidents = 100
    return round(0.30*P + 0.20*A + 0.20*E + 0.20*D + 0.10*H, 1)

def risk_level(s):
    return "Low" if s < 25 else "Moderate" if s < 50 else "High" if s < 75 else "Critical"
