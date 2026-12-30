"""Numbers-grounded explanations, with a pluggable LLM and a deterministic fallback.

Every sentence the agent emits is tied to figures taken from the score payload.
`verify()` re-parses the finished text and checks each number against the
payload, so a sentence that invents a figure is caught rather than shown.

Backends
--------
deterministic : templates built from the payload (always available, offline)
llm           : any OpenAI-compatible chat endpoint (env: ROADGUARD_LLM_BASE_URL,
                ROADGUARD_LLM_API_KEY, ROADGUARD_LLM_MODEL). Sentences that fail
                verification are dropped and replaced by the template sentence.
simulated     : a deliberately imperfect backend used by the evaluation to
                measure the guard, not shipped in the UI.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
DATE_RE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")


# --------------------------------------------------------------------------- #
# payload
# --------------------------------------------------------------------------- #
def build_payload(row, score, rank, n_segments, tier, action, expected, model_name,
                  asset_type=None):
    comps = row["components"]
    ranked = sorted(comps.items(), key=lambda kv: -kv[1]["contribution"])
    top1, top2 = ranked[0], ranked[1]
    figures = {
        "score": {"value": score, "fmt": "{:.0f}"},
        "rank": {"value": rank, "fmt": "{:d}"},
        "n_segments": {"value": n_segments, "fmt": "{:d}"},
        "inc_12m": {"value": row["inc_12m"], "fmt": "{:d}"},
        "serious_12m": {"value": row["serious_12m"], "fmt": "{:d}"},
        "inc_rate": {"value": row["inc_rate_100m"], "fmt": "{:.1f}"},
        "pci": {"value": row["pci"], "fmt": "{:.0f}"},
        "pci_gap": {"value": round(100 - row["pci"], 1), "fmt": "{:.0f}"},
        "lux": {"value": row["lux"], "fmt": "{:.1f}"},
        "lux_target": {"value": 28.0, "fmt": "{:.0f}"},
        "aadt": {"value": int(row["aadt"]), "fmt": "{:,d}"},
        "backlog": {"value": round(row["backlog_months"], 1), "fmt": "{:.0f}"},
        "curvature": {"value": row["curvature"], "fmt": "{:.2f}"},
        "drainage": {"value": round(row["drainage"], 2), "fmt": "{:.2f}"},
        "confidence": {"value": row["confidence"], "fmt": "{:.2f}"},
        "length_km": {"value": row["length_km"], "fmt": "{:.2f}"},
        "top1_points": {"value": top1[1]["contribution"], "fmt": "{:.1f}"},
        "top2_points": {"value": top2[1]["contribution"], "fmt": "{:.1f}"},
        "top2_sum": {"value": round(top1[1]["contribution"] + top2[1]["contribution"], 1), "fmt": "{:.1f}"},
        "cost": {"value": action["cost_egp"], "fmt": "{:,.0f}"},
        "crew_days": {"value": action["crew_days"], "fmt": "{:.1f}"},
        "effect_pct": {"value": round(action["effect"] * 100), "fmt": "{:.0f}"},
        "incidents_avoided": {"value": expected["incidents_avoided"], "fmt": "{:.2f}"},
        "horizon_months": {"value": expected["horizon_months"], "fmt": "{:d}"},
    }
    payload = {
        "segment_id": row["segment_id"],
        "corridor": row["name"],
        "district": row["district"],
        "score": score, "rank": rank, "n_segments": n_segments, "tier": tier,
        "model": model_name,
        "top1": {"key": top1[0], "label": top1[1]["label"], "points": top1[1]["contribution"]},
        "top2": {"key": top2[0], "label": top2[1]["label"], "points": top2[1]["contribution"]},
        "components": {k: {"points": v["points"], "contribution": v["contribution"],
                           "weight": v["weight"], "label": v["label"]}
                       for k, v in comps.items()},
        "action": action,
        "expected": expected,
        "confidence": row["confidence"],
        "missing": row["missing_data"],
        "inspection_date": row["last_inspection"],
        "survey_date": row["last_light_survey"],
        "figures": figures,
        # fixed wording constants (a scale maximum, the unit "per 100M vehicle-km");
        # declared here so the verifier does not have to guess
        "constants": [100, 12],
    }
    if asset_type is not None:
        payload["asset_type"] = {"id": asset_type.id, "label": asset_type.label,
                                 "unit": asset_type.unit}
    return payload


def _f(payload, key):
    fig = payload["figures"][key]
    return fig["fmt"].format(fig["value"])


# --------------------------------------------------------------------------- #
# deterministic backend
# --------------------------------------------------------------------------- #
SENTENCE_KEYS = ["rank", "drivers", "incidents", "pavement", "lighting",
                 "maintenance", "action", "effect", "confidence"]


def deterministic_explain(payload):
    p = payload
    missing = p["missing"]
    conf_note = ("no data gaps" if not missing
                 else "gaps: " + "; ".join(missing))
    sentences = [
        {"key": "rank",
         "text": (f"{p['segment_id']} on {p['corridor']} ranks {_f(p,'rank')} of "
                  f"{_f(p,'n_segments')} monitored segments with a priority index of "
                  f"{_f(p,'score')} ({p['tier'].lower()} tier)."),
         "figures": ["rank", "n_segments", "score"]},
        {"key": "drivers",
         "text": (f"The two largest drivers are {p['top1']['label'].lower()} at "
                  f"{_f(p,'top1_points')} points and {p['top2']['label'].lower()} at "
                  f"{_f(p,'top2_points')} points, {_f(p,'top2_sum')} of 100 in total."),
         "figures": ["top1_points", "top2_points", "top2_sum"]},
        {"key": "incidents",
         "text": (f"The segment recorded {_f(p,'inc_12m')} reported incidents in the last "
                  f"12 months, {_f(p,'serious_12m')} of them serious or fatal, an incident "
                  f"rate of {_f(p,'inc_rate')} per 100 million vehicle-km."),
         "figures": ["inc_12m", "serious_12m", "inc_rate"]},
        {"key": "pavement",
         "text": (f"Pavement condition index is {_f(p,'pci')}, {_f(p,'pci_gap')} points below "
                  f"the scale maximum, from an inspection dated {p['inspection_date']}."),
         "figures": ["pci", "pci_gap"]},
        {"key": "lighting",
         "text": (f"Night-time illuminance is {_f(p,'lux')} lux against a target of "
                  f"{_f(p,'lux_target')} lux, on a section carrying {_f(p,'aadt')} vehicles per day."),
         "figures": ["lux", "lux_target", "aadt"]},
        {"key": "maintenance",
         "text": (f"The section is {_f(p,'backlog')} months past its maintenance cycle over "
                  f"{_f(p,'length_km')} km of road."),
         "figures": ["backlog", "length_km"]},
        {"key": "action",
         "text": (f"Recommended action is {p['action']['label'].lower()} at an estimated cost of "
                  f"EGP {_f(p,'cost')} and {_f(p,'crew_days')} crew-days with {p['action']['team_name']}."),
         "figures": ["cost", "crew_days"]},
        {"key": "effect",
         "text": (f"Expected effect is a {_f(p,'effect_pct')}% reduction on the affected risk "
                  f"component, about {_f(p,'incidents_avoided')} incidents avoided over "
                  f"{_f(p,'horizon_months')} months."),
         "figures": ["effect_pct", "incidents_avoided", "horizon_months"]},
        {"key": "confidence",
         "text": f"Confidence is {_f(p,'confidence')} ({conf_note}).",
         "figures": ["confidence"]},
    ]
    return {"sentences": sentences, "backend": "deterministic"}


# --------------------------------------------------------------------------- #
# verification
# --------------------------------------------------------------------------- #
def _parse_numbers(text):
    out = []
    for raw in NUM_RE.findall(text):
        cleaned = raw.replace(",", "")
        try:
            out.append((raw, float(cleaned)))
        except ValueError:
            continue
    return out


def _figure_values(payload, keys=None):
    """Numeric values a sentence may legitimately quote: raw and as displayed."""
    vals = []
    for k, f in payload["figures"].items():
        if keys is not None and k not in keys:
            continue
        vals.append(f["value"])
        try:
            vals.append(float(f["fmt"].format(f["value"]).replace(",", "")))
        except (ValueError, KeyError):
            pass
    return vals


def _matches(value, allowed):
    for a in allowed:
        tol = max(0.051, abs(a) * 0.005)
        if abs(value - a) <= tol:
            return True
        # percentage form of a fraction
        if abs(value - a * 100) <= max(0.051, abs(a * 100) * 0.005):
            return True
    return False


def verify(explanation, payload):
    """Check every number in every sentence against the payload."""
    dates = {payload["inspection_date"], payload["survey_date"]}
    # identifiers (segment id, corridor name) are labels, not claims: mask them
    # before parsing numbers so "SEG-0373" or "26th of July corridor" do not
    # count as invented figures
    masks = [payload["segment_id"], payload["corridor"], payload.get("district", "")]
    results = []
    for sent in explanation["sentences"]:
        text = sent["text"]
        text_wo_dates = DATE_RE.sub(" ", text)
        for m in masks:
            if m:
                text_wo_dates = text_wo_dates.replace(m, " ")
        allowed_keys = sent.get("figures") or list(payload["figures"])
        allowed = _figure_values(payload, set(allowed_keys)) + list(payload.get("constants", []))
        allowed_all = _figure_values(payload) + list(payload.get("constants", []))
        bad = []
        for raw, val in _parse_numbers(text_wo_dates):
            ok_local = _matches(val, allowed)
            ok_global = _matches(val, allowed_all)
            if not (ok_local and ok_global):
                bad.append(raw)
        # a date in the text must be one of the payload dates
        for d in DATE_RE.findall(DATE_RE.sub(" ", text) if False else text):
            if d not in dates:
                bad.append(d)
        results.append({"key": sent.get("key"), "text": text,
                        "supported": not bad, "unsupported": bad})
    total = sum(len(r["text"].split()) for r in results)
    unsupported = [b for r in results for b in r["unsupported"]]
    return {
        "sentences": results,
        "n_sentences": len(results),
        "n_unsupported": len(unsupported),
        "unsupported": unsupported,
        "sentence_support_rate": round(sum(1 for r in results if r["supported"]) / max(1, len(results)), 4),
        "claim_support_rate": round(1 - len(unsupported) / max(1, len(_parse_numbers(" ".join(r["text"] for r in results)))), 4),
        "words": total,
    }


# --------------------------------------------------------------------------- #
# LLM backend (optional) with deterministic fallback
# --------------------------------------------------------------------------- #
def llm_available():
    return bool(os.environ.get("ROADGUARD_LLM_API_KEY") and os.environ.get("ROADGUARD_LLM_BASE_URL"))


def _call_llm(payload, timeout=25):
    base = os.environ["ROADGUARD_LLM_BASE_URL"].rstrip("/")
    model = os.environ.get("ROADGUARD_LLM_MODEL", "gpt-4o-mini")
    prompt = (
        "You are RoadGuard's explanation agent. Rewrite the facts below as 6 short sentences "
        "for a maintenance manager. Rules: use only numbers that appear in the figures block; "
        "never introduce a number that is not there; keep every sentence under 30 words. "
        "Reply with JSON: {\"sentences\":[{\"key\":\"...\",\"text\":\"...\",\"figures\":[\"figure_key\"]}]}\n\n"
        + json.dumps({"segment": payload["segment_id"], "corridor": payload["corridor"],
                      "tier": payload["tier"], "top_drivers": [payload["top1"], payload["top2"]],
                      "action": payload["action"], "expected": payload["expected"],
                      "figures": {k: v["value"] for k, v in payload["figures"].items()}},
                     ensure_ascii=False)
    )
    body = json.dumps({"model": model, "temperature": 0,
                       "messages": [{"role": "user", "content": prompt}],
                       "response_format": {"type": "json_object"}}).encode()
    req = urllib.request.Request(
        base + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ["ROADGUARD_LLM_API_KEY"]})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


def explain(payload, prefer_llm=True):
    """Explain a segment. Falls back to templates per sentence when ungrounded."""
    fallback = deterministic_explain(payload)
    if not (prefer_llm and llm_available()):
        return fallback, {"backend": "deterministic", "llm_sentences_kept": 0, "llm_sentences_dropped": 0}
    try:
        raw = _call_llm(payload)
    except Exception as exc:                        # network, quota, bad JSON
        return fallback, {"backend": "deterministic", "llm_error": str(exc)[:200],
                          "llm_sentences_kept": 0, "llm_sentences_dropped": 0}
    kept, dropped = [], 0
    by_key = {s["key"]: s for s in fallback["sentences"]}
    for sent in raw.get("sentences", [])[:9]:
        text = str(sent.get("text", "")).strip()
        if not text:
            continue
        cand = {"key": sent.get("key", "llm"), "text": text, "figures": sent.get("figures") or []}
        check = verify({"sentences": [cand]}, payload)
        if check["n_unsupported"] == 0:
            kept.append(cand)
        else:
            dropped += 1
    if len(kept) < 4:
        return fallback, {"backend": "deterministic", "llm_sentences_kept": len(kept),
                          "llm_sentences_dropped": dropped, "reason": "too few grounded sentences"}
    used_keys = {s["key"] for s in kept}
    for key, sent in by_key.items():
        if key not in used_keys and key in ("effect", "confidence", "action"):
            kept.append(sent)
    return {"sentences": kept, "backend": "llm+guard"}, {
        "backend": "llm+guard", "llm_sentences_kept": len(kept), "llm_sentences_dropped": dropped}


# --------------------------------------------------------------------------- #
# simulated (imperfect) backend - evaluation only
# --------------------------------------------------------------------------- #
def simulated_llm_explain(payload, error_rate=0.5, seed=0):
    """A stand-in for an LLM that paraphrases and sometimes invents a number."""
    import random
    rng = random.Random(seed)
    base = deterministic_explain(payload)
    out = []
    for sent in base["sentences"]:
        text = sent["text"]
        if rng.random() < error_rate:
            kind = rng.choice(["inflate", "fabricate", "wrongdate"])
            if kind == "inflate":
                nums = NUM_RE.findall(text)
                if nums:
                    n = rng.choice(nums)
                    val = float(n.replace(",", ""))
                    text = text.replace(n, f"{val * 1.35:.1f}", 1)
            elif kind == "fabricate":
                text = text + " This is projected to cut fatalities by 42%."
            else:
                text = DATE_RE.sub("2025-07-01", text, 1)
        out.append({"key": sent["key"], "text": text, "figures": sent["figures"]})
    return {"sentences": out, "backend": "simulated_llm"}
