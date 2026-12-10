"""Windscreen frost model for the coming night.

Port of the KrabCast windscreen model: the glass temperature
is derived from a radiation balance, then frost, dew, frozen rain, glaze, rime
and snow are accumulated hour by hour over the parked period. A 9-member
pseudo-ensemble (perturbed temperature, cloud and wind) gives a probability.

Input: the `data` object of Infoplaza Platform v1/weather/forecast (hourly).
Pure computation without Home Assistant imports, so it can be run standalone.
"""

from __future__ import annotations

import math
import statistics
from datetime import datetime, time, timedelta

# Parking situations (reference: Hx). "garage" means no exposure at all.
SITES = {
    "open": {"skyView": 1.0},
    "street": {"skyView": 0.6, "windShelter": 0.7},
    "tree": {"skyView": 0.4},
    "carport": {"skyView": 0.1},
    "garage": None,
}

# Model constants (reference: Jm).
P = {
    "emissivity": 0.9,
    "windscreenTiltDeg": 60,
    "windFactor": 0.55,
    "hInside": 3,
    "solarGainK": 0.008,
    "depoEfficiency": 0.15,
    "rainFilmGm2": 80,
    "drainPerHour": 0.7,
    "freezingRainGperMm": 300,
    "rimeFogGm2PerHour": 2,
    "hardIceWeight": 1.5,
    "meltT": 1,
    "meltRate": 20,
    "warmupHours": 1,
    "indexScale": 35,
    "bWaas": 1,
    "bLicht": 3,
    "bStevig": 5,
    "bDik": 8,
    "probSlope": 0.8,
    "minutesPerIndex": 0.6,
}
SIGMA = 5.67e-8
CP_AIR = 1005
PRESSURE = 1013
ROUGH_FROST_SPREAD = 2  # Td - Tglass for feathery hoar frost
ROUGH_FROST_WIND = 2  # m/s
ROUGH_FROST_MIN_GM2 = 15
SNOW_WEIGHT = 20
PROTECT_PROBABILITY = 0.3

CATEGORIES = ["geen", "waas", "lichte_rijp", "stevige_rijp", "dik_ijs"]
CATEGORY_TEXT = {
    "geen": "no frost expected",
    "waas": "a thin haze on the windscreen",
    "lichte_rijp": "light frost",
    "stevige_rijp": "solid frost",
    "dik_ijs": "thick ice",
}
DEPOSITS = ["dunne_rijp", "ruige_rijp", "aanzetrijp", "bevroren_dauw", "bevroren_regen", "ijzel", "sneeuw"]
DEPOSIT_TEXT = {
    "dunne_rijp": "thin frost",
    "ruige_rijp": "hoar frost",
    "aanzetrijp": "rime (freezing fog)",
    "bevroren_dauw": "frozen dew",
    "bevroren_regen": "frozen rain",
    "ijzel": "glaze ice",
    "sneeuw": "snow",
}
REMOVALS = ["makkelijk", "matig", "lastig", "zeer_lastig"]
DEPOSIT_REMOVAL = {
    "dunne_rijp": "makkelijk",
    "ruige_rijp": "matig",
    "aanzetrijp": "matig",
    "bevroren_dauw": "lastig",
    "bevroren_regen": "lastig",
    "ijzel": "zeer_lastig",
    "sneeuw": "makkelijk",
}
REMOVAL_MINUTES = {"makkelijk": 0, "matig": 0.5, "lastig": 2, "zeer_lastig": 4}

FROST = ["frostThin", "frostRough", "frostFog"]
HARD_ICE = ["glazeIce", "rainIce", "dewIce"]
WATER = ["rainWater", "dewWater"]


# --- physics -----------------------------------------------------------------

def clamp(v, lo, hi):
    return min(hi, max(lo, v))


def es_water(t):
    return 6.112 * math.exp(17.62 * t / (243.12 + t))


def es_ice(t):
    return 6.112 * math.exp(22.46 * t / (272.62 + t))


def spec_humidity(e):
    return 0.622 * e / (PRESSURE - 0.378 * e)


def dewpoint(t, rh):
    n = math.log(max(rh, 1) / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * n / (17.62 - n)


def quantile(values, q):
    s = sorted(values)
    i = (len(s) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def effective_cloud(h):
    if any(h.get(k) is not None for k in ("cloudLow", "cloudMid", "cloudHigh")):
        return clamp((h.get("cloudLow") or 0) + 0.6 * (h.get("cloudMid") or 0) + 0.2 * (h.get("cloudHigh") or 0), 0, 1)
    return clamp(h.get("cloudTotal") or 0, 0, 1) * 0.85


def wind_shelter(site, wind_dir):
    by_dir = site.get("windShelterByDir")
    if by_dir and wind_dir is not None:
        return by_dir[round((wind_dir % 360) / (360 / len(by_dir))) % len(by_dir)]
    return site.get("windShelter", 1)


def glass_temperature(h, site):
    """Windscreen temperature from a longwave radiation balance."""
    td = h["td2m"] if h.get("td2m") is not None else dewpoint(h["t2m"], h.get("rh") or 90)
    tk = h["t2m"] + 273.15
    e = es_water(td)
    clear_emis = 1.24 * (e / tk) ** (1 / 7)
    cloud = effective_cloud(h)
    sky_emis = clear_emis + (1 - clear_emis) * cloud
    view = (1 + math.cos(math.radians(P["windscreenTiltDeg"]))) / 2 * site.get("skyView", 1)
    hc = 5.7 + 3.8 * max(0.3, P["windFactor"] * h["wind10"] * wind_shelter(site, h.get("windDir")))
    eps = P["emissivity"]
    cooling = eps * SIGMA * tk**4 * (1 - sky_emis) * view / (hc + P["hInside"] + 4 * eps * SIGMA * tk**3)
    tg = h["t2m"] - cooling + P["solarGainK"] * site.get("solarFactor", 1) * (h.get("shortwave") or 0)
    return tg, td, hc, cloud


def scale_down(state, keys, amount):
    total = sum(state[k] for k in keys)
    if total <= 0 or amount <= 0:
        return
    f = max(0, 1 - amount / total)
    for k in keys:
        state[k] *= f


def accumulate(hours, site):
    """Run the deposit model over one member's hourly series."""
    s = dict.fromkeys(["rainWater", "dewWater", *FROST, *HARD_ICE, "snowMm", "clearCalmHours"], 0.0)
    s.update(tgMin=math.inf, glaze=False, frozenRain=False, fog=False)
    total = lambda keys: sum(s[k] for k in keys)  # noqa: E731

    for idx, h in enumerate(hours):
        tg, td, hc, cloud = glass_temperature(h, site)
        s["tgMin"] = min(s["tgMin"], tg)
        if cloud < 0.3 and h["wind10"] < 3:
            s["clearCalmHours"] += 1

        q_air = spec_humidity(es_water(td))
        q_glass = spec_humidity(es_ice(tg) if tg < 0 else es_water(tg))
        flux = P["depoEfficiency"] * (hc / CP_AIR) * (q_air - q_glass) * 3.6e6  # g/m2 per hour
        warmup = idx < P["warmupHours"]
        precip = h["precip"]
        ptype = h.get("ptype") or (("snow" if h["t2m"] <= 0.5 else "rain") if precip > 0 else "none")

        if ptype == "fzra" or (ptype == "rain" and precip > 0 and tg < 0):
            s["glazeIce"] += P["freezingRainGperMm"] * precip
            s["glaze"] = True
        elif ptype in ("rain", "sleet") and precip > 0:
            s["rainWater"] += max(0, P["rainFilmGm2"] - total(WATER))
        elif ptype == "snow" and precip > 0:
            s["snowMm"] += precip
        else:
            s["rainWater"] *= P["drainPerHour"]
            s["dewWater"] *= P["drainPerHour"]

        if tg < 0:
            if total(WATER) > 1:
                s["rainIce"] += s["rainWater"]
                s["dewIce"] += s["dewWater"]
                if s["rainWater"] > 0.5:
                    s["frozenRain"] = True
            s["rainWater"] = s["dewWater"] = 0
            if not warmup:
                if flux >= 0:
                    calm = h["wind10"] * wind_shelter(site, h.get("windDir")) <= ROUGH_FROST_WIND
                    if td - tg >= ROUGH_FROST_SPREAD and calm:
                        s["frostRough"] += flux
                    else:
                        s["frostThin"] += flux
                else:
                    scale_down(s, FROST, -flux)
            if (h.get("visibility") if h.get("visibility") is not None else 1e5) < 1000:
                s["frostFog"] += P["rimeFogGm2PerHour"]
                s["fog"] = True
        else:
            if not warmup:
                if flux >= 0:
                    s["dewWater"] += flux
                else:
                    m = -flux
                    y = min(s["dewWater"], m)
                    s["dewWater"] -= y
                    s["rainWater"] = max(0, s["rainWater"] - (m - y))
            if tg > P["meltT"]:
                scale_down(s, FROST, min(P["meltRate"], total(FROST)))
                scale_down(s, HARD_ICE, min(P["meltRate"], total(HARD_ICE)))

    s["frostIce"] = total(FROST)
    s["hardIce"] = total(HARD_ICE)
    s["ice"] = s["frostIce"] + P["hardIceWeight"] * s["hardIce"]
    return s


def deposit_mix(s):
    rough = s["frostThin"] + s["frostRough"] >= ROUGH_FROST_MIN_GM2
    amounts = {
        "dunne_rijp": s["frostThin"] + (0 if rough else s["frostRough"]),
        "ruige_rijp": s["frostRough"] if rough else 0,
        "aanzetrijp": s["frostFog"],
        "bevroren_dauw": P["hardIceWeight"] * s["dewIce"],
        "bevroren_regen": P["hardIceWeight"] * s["rainIce"],
        "ijzel": P["hardIceWeight"] * s["glazeIce"],
        "sneeuw": SNOW_WEIGHT * s["snowMm"],
    }
    total = sum(amounts.values())
    if total < 1:
        return {}
    return {k: v / total for k, v in amounts.items() if v > 0}


def dominant_deposit(mixes, index):
    if not mixes or index < P["bWaas"]:
        return None, None
    avg = {k: sum(m.get(k, 0) for m in mixes) / len(mixes) for k in DEPOSITS}
    total = sum(avg.values())
    if total <= 0:
        return None, None
    avg = {k: v / total for k, v in avg.items()}
    dominant = max(DEPOSITS, key=lambda k: avg[k])
    relevant = [k for k in DEPOSITS if avg[k] >= 0.2 or k == dominant]
    removal = max((DEPOSIT_REMOVAL[k] for k in relevant), key=REMOVALS.index)
    return dominant, removal


def ice_index(ice):
    return 10 * (1 - math.exp(-ice / P["indexScale"]))


def category(index):
    if index >= P["bDik"]:
        return "dik_ijs"
    if index >= P["bStevig"]:
        return "stevige_rijp"
    if index >= P["bLicht"]:
        return "lichte_rijp"
    if index >= P["bWaas"]:
        return "waas"
    return "geen"


def pseudo_ensemble(hours):
    members = []
    for dc in (-0.25, 0, 0.25):
        for wf in (0.7, 1, 1.3):
            dt = dc * -2
            members.append([
                {
                    **h,
                    "t2m": h["t2m"] + dt,
                    "td2m": h["td2m"] + dt if h.get("td2m") is not None else None,
                    "wind10": h["wind10"] * wf,
                    "cloudTotal": clamp(h["cloudTotal"] + dc, 0, 1) if h.get("cloudTotal") is not None else None,
                }
                for h in hours
            ])
    return members


def evaluate(hours, site):
    members = pseudo_ensemble(hours)
    runs = [accumulate(m, site) for m in members]
    idx = [max(P["bDik"], ice_index(r["ice"])) if r["glaze"] else ice_index(r["ice"]) for r in runs]
    probability = sum(1 / (1 + math.exp(-(i - P["bLicht"]) / P["probSlope"])) for i in idx) / len(idx)
    index = statistics.median(idx)
    share = lambda pred: sum(1 for r in runs if pred(r)) / len(runs)  # noqa: E731
    flags = {
        "glaze": share(lambda r: r["glaze"]) >= 0.3,
        "snow": share(lambda r: r["snowMm"] >= 1) >= 0.3,
        "frozen_rain": share(lambda r: r["frozenRain"]) >= 0.3,
        "freezing_fog": share(lambda r: r["fog"]) >= 0.3,
    }
    reasons = [k for k, v in flags.items() if v]
    clear_calm = statistics.median(r["clearCalmHours"] for r in runs)
    if clear_calm >= 3 and index >= P["bWaas"]:
        reasons.append(f"clear_calm_{round(clear_calm)}h")
    tg_min = statistics.median(r["tgMin"] for r in runs)
    if min(h["t2m"] for h in hours) > 0 and tg_min < 0 and index >= P["bWaas"]:
        reasons.append("radiative_frost")
    dominant, removal = dominant_deposit([deposit_mix(r) for r in runs], index)
    minutes = round(index * P["minutesPerIndex"] * 2) / 2 + (2 if flags["snow"] else 0)
    minutes += REMOVAL_MINUTES[removal] if removal else 0
    return {
        "probability": probability,
        "index": index,
        "index_p10": quantile(idx, 0.1),
        "index_p90": quantile(idx, 0.9),
        "category": category(index),
        "minutes": minutes,
        "ice_gm2": statistics.median(r["ice"] for r in runs),
        "glass_min": tg_min,
        "flags": flags,
        "reasons": reasons,
        "deposit": dominant,
        "removal": removal,
    }


# --- forecast input ----------------------------------------------------------

def to_model_hour(h):
    precip = h.get("precipIntensity") or 0
    ptype = h.get("precipType") if precip > 0 else None
    if ptype == "hail":
        ptype = "sleet"
    humidity = h.get("humidity")
    return {
        "time": h["time"],
        "t2m": h["temperature"],
        "td2m": h.get("dewPoint"),
        "rh": humidity * 100 if humidity is not None else None,
        "wind10": h.get("windSpeed") or 0,
        "windDir": h.get("windBearing"),
        "cloudTotal": h.get("cloudCover"),
        "precip": precip,
        "ptype": ptype,
        "visibility": h.get("visibility"),
        "shortwave": h.get("globalRadiation"),
    }


def night_window(now: datetime, park_from: time, depart: time) -> tuple[datetime, datetime]:
    """Parked period: from park_from (or the current hour if later) until the next depart."""
    start = now.replace(hour=park_from.hour, minute=park_from.minute, second=0, microsecond=0)
    if start < now:  # already parked: count from the current hour
        start = now.replace(minute=0, second=0, microsecond=0)
    end = start.replace(hour=depart.hour, minute=depart.minute)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def summary(result, protect):
    if result is None:
        return "Car is in the garage, no screen needed."
    pct = round(result["probability"] * 100)
    text = f"{CATEGORY_TEXT[result['category']].capitalize()} ({pct}% chance), windscreen down to {result['glass_min']:.1f} °C."
    if result["deposit"]:
        text += f" Mostly {DEPOSIT_TEXT[result['deposit']]}."
    if result["flags"]["snow"]:
        text += " Snow expected."
    text += " Put the screen on the car." if protect else " No screen needed."
    return text


def analyse(forecast: dict, now: datetime, site_name: str, park_from: time, depart: time,
            threshold: float = PROTECT_PROBABILITY) -> dict:
    """Run the model on a v1/weather/forecast `data` object for the coming night."""
    start, end = night_window(now, park_from, depart)
    hours = [
        to_model_hour(h) for h in sorted(forecast.get("hourly", []), key=lambda h: h["time"])
        if start.timestamp() <= h["time"] <= end.timestamp() and h.get("temperature") is not None
    ]
    out = {
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "site": site_name,
        "hours": len(hours),
        "air_min": min(h["t2m"] for h in hours) if hours else None,
        "protect": False,
        "category": None,
        "probability": None,
        "glass_min": None,
    }
    site = SITES[site_name]
    if site is None:
        out.update(category="geen", summary=summary(None, False))
        return out
    if not hours:
        out.update(summary="No forecast hours available for the coming night.")
        return out

    r = evaluate(hours, site)
    # Reference rule (probability + category), plus snow: a screen keeps that off too.
    protect = (r["probability"] >= threshold and r["category"] != "geen") or r["flags"]["snow"]
    out.update(
        protect=protect,
        category=r["category"],
        probability=round(r["probability"], 2),
        index=round(r["index"], 1),
        index_p10=round(r["index_p10"], 1),
        index_p90=round(r["index_p90"], 1),
        glass_min=round(r["glass_min"], 1),
        ice_gm2=round(r["ice_gm2"], 1),
        scrape_minutes=r["minutes"],
        deposit=r["deposit"],
        removal=r["removal"],
        reasons=r["reasons"],
        flags=r["flags"],
        summary=summary(r, protect),
    )
    return out
