"""RoadGuard AI web application.

Pages
  /                 ranked segment list + risk map
  /segment/<id>     segment detail: risk breakdown, evidence, explanation, action
  /plan             constrained maintenance planner
  /orders           SAP order drafts and approvals
  /audit            hash-chained audit trail

Mock SAP interface (everything simulated)
  /sap/api/v1/$metadata, /Assets, /Teams, /Materials, /MaintenanceOrderDrafts,
  /MaintenanceOrders, approve and reject actions. Requires the X-API-Key header.
"""
from __future__ import annotations

import json
import os
import random
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, make_response, redirect, render_template, request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from roadguard import config as C            # noqa: E402
from roadguard import asset_types           # noqa: E402
from roadguard import explain as explain_mod  # noqa: E402
from roadguard import features, irap, models, optimize, pipeline  # noqa: E402

import i18n                                  # noqa: E402
import sap_client                            # noqa: E402
import store                                 # noqa: E402

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False
SAP_API_KEY = os.environ.get("ROADGUARD_SAP_API_KEY", "demo-sap-key-2026")

STATE = {}


class MockSap:
    """The in-memory SAP mock, behind the same interface the OData client uses."""

    @staticmethod
    def assets():
        return {"value": [{"AssetId": r["asset_id"],
                           "FunctionalLocation": f"CAI-ROAD-{r['segment_id'].split('-')[1]}-{r['km_start']:.1f}",
                           "SegmentId": r["segment_id"], "Corridor": r["name"],
                           "LengthKm": r["length_km"], "HighwayClass": r["highway"],
                           "Simulated": True} for r in STATE["rows"]]}

    @staticmethod
    def teams():
        return {"value": [dict(t, Simulated=True) for t in C.CREWS]}

    @staticmethod
    def materials():
        return {"value": [dict(m, Simulated=True) for m in C.MATERIALS]}

    @staticmethod
    def create_draft(payload):
        order, err = create_draft(payload)
        if err:
            raise sap_client.ODataError(err[0])
        return {"d": order}


SAP = sap_client.SapGateway.from_env(MockSap())


# --------------------------------------------------------------------------- #
# startup
# --------------------------------------------------------------------------- #
def _tier(score):
    return "CRITICAL" if score >= 85 else ("HIGH" if score >= 70 else
                                           ("MEDIUM" if score >= 50 else "LOW"))


def build_rail_state():
    """Rail rows in the shape the pages expect, from the rail simulation."""
    from roadguard import rail as rail_mod
    world = rail_mod.build_world()
    model = rail_mod.fit(world)
    rows = rail_mod.score(world, model)
    hist = {}
    for inc in world["incidents"]:
        hist[inc["segment_id"]] = hist.get(inc["segment_id"], 0) + 1
    top = max((r["score"] for r in rows), default=1.0) or 1.0
    out = []
    for r in rows:
        seg = next(x for x in world["segments"] if x["segment_id"] == r["segment_id"])
        score = 100.0 * r["score"] / top
        out.append({
            "segment_id": r["segment_id"], "asset": "rail", "name": r["name"],
            "district": r["region"], "region": r["region"], "score": round(score, 1),
            "tier": _tier(score), "inc_12m": hist.get(r["segment_id"], 0),
            "pred_incidents_6m": round(r["score"], 2), "confidence": 0.8,
            "missing_data": not seg["osm"].get("maxspeed_kph") or not seg["osm"].get("tracks"),
            "stars": None, "length_km": r["length_km"], "geometry": seg["geometry"],
            "crossings": r["crossings"], "curvature": seg["curvature"],
            "station_km": seg.get("station_km"), "osm": seg["osm"],
            "lat": seg["lat"], "lon": seg["lon"],
        })
    out.sort(key=lambda r: -r["score"])
    for i, r in enumerate(out, 1):
        r["rank"] = i
        r["n_segments_total"] = len(out)
        r["asset_id"] = f"EGR-{i:04d}"
    km = sum(r["length_km"] for r in out)
    return {"world": world, "rows": out, "model": model,
            "kpis": {"segments": len(out), "km": round(km, 1),
                     "corridors": len({r["name"] for r in out}),
                     "critical": sum(1 for r in out if r["tier"] == "CRITICAL"),
                     "high": sum(1 for r in out if r["tier"] == "HIGH"),
                     "missing_data": sum(1 for r in out if r["missing_data"]),
                     "expected_incidents_6m": round(sum(r["pred_incidents_6m"] for r in out), 1),
                     "avg_confidence": 0.8}}


def build_state():
    world = pipeline.load_world(ROOT / "data" / "world.json")
    # load the pre-trained bundle when it exists so a cold start on a free
    # hosting tier does not have to refit the models on every boot
    trained = pipeline.load_trained() or pipeline.train_models(world)
    res = pipeline.score_all(world, trained=trained)
    rows = res["rows"]
    by_id = {r["segment_id"]: r for r in rows}
    for i, r in enumerate(sorted(rows, key=lambda r: r["segment_id"]), 1):
        r["asset_id"] = f"EG-CAI-RD-{i:04d}"
    STATE.update({
        "world": world, "trained": trained, "rows": rows, "by_id": by_id,
        "built_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "irap_summary": irap.summarise(world["segments"]),
        "effects": trained.get("effects", {}),
    })
    STATE["sap_health"] = SAP.health()
    STATE["asset"] = asset_types.get(os.environ.get("ROADGUARD_ASSET", "roads"))
    STATE["assets"] = {"roads": {"rows": rows, "world": world, "trained": trained,
                                 "kpis": kpis_from(rows)}}
    try:
        STATE["assets"]["rail"] = build_rail_state()
    except Exception as exc:            # rail must never take the app down
        STATE["rail_error"] = str(exc)


def selected_asset():
    """The asset type the pages show: ?asset= wins, else the cookie, else roads."""
    want = request.args.get("asset") or request.cookies.get("roadguard_asset") or "roads"
    if want not in STATE.get("assets", {}):
        want = "roads"
    return want


def rows():
    return STATE["assets"][selected_asset()]["rows"]


def row(sid):
    hit = STATE["by_id"].get(sid)
    if hit:
        return hit
    for a in STATE.get("assets", {}).values():
        for r in a.get("rows", []):
            if r["segment_id"] == sid:
                return r
    return None


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def kpis_from(rs):
    """KPIs for a list of rows, no request context needed (used at startup)."""
    return {
        "segments": len(rs),
        "critical": sum(1 for r in rs if r["tier"] == "CRITICAL"),
        "high": sum(1 for r in rs if r["tier"] == "HIGH"),
        "missing_data": sum(1 for r in rs if r["missing_data"]),
        "expected_incidents_6m": round(sum(r["pred_incidents_6m"] for r in rs), 1),
        "avg_confidence": round(sum(r["confidence"] for r in rs) / max(len(rs), 1), 2),
        "km": round(sum(r["length_km"] for r in rs), 1),
        "corridors": len({r["name"] for r in rs}),
    }


def kpis():
    sel = STATE.get("assets", {}).get(selected_asset())
    if sel and "kpis" in sel:
        return sel["kpis"]
    rs = rows()
    total_risk = sum(r["pred_incidents_6m"] for r in rs)
    return {
        "segments": len(rs),
        "critical": sum(1 for r in rs if r["tier"] == "CRITICAL"),
        "high": sum(1 for r in rs if r["tier"] == "HIGH"),
        "missing_data": sum(1 for r in rs if r["missing_data"]),
        "expected_incidents_6m": round(total_risk, 1),
        "avg_confidence": round(sum(r["confidence"] for r in rs) / len(rs), 2),
        "km": round(sum(r["length_km"] for r in rs), 1),
        "corridors": len({r["name"] for r in rs}),
    }


def _bootstrap_numbers():
    """Intervals and sample sizes for the About page, from reports/bootstrap_ci.json."""
    p = ROOT / "reports" / "bootstrap_ci.json"
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text())
        agg = d["aggregate"]
    except (json.JSONDecodeError, OSError, KeyError):
        return {}

    def rng(key, metric):
        lo, hi = agg[key]["ci_typical"][metric]
        return f"{lo:.2f}-{hi:.2f}"

    share = d.get("share_of_ceiling", {})
    return {
        "n_segments": d.get("segments"), "n_seeds": len(d.get("seeds", [])),
        "n_boot": d.get("bootstrap_resamples"),
        "future_months": d.get("future_months"),
        "deployed_p25_ci": rng("deployed", "p@25"),
        "manager_p25_ci": rng("manager", "p@25"),
        "ceiling_p25_ci": rng("ceiling", "p@25"),
        "deployed_p10_ci": rng("deployed", "p@10"),
        "manager_p10_ci": rng("manager", "p@10"),
        "deployed_spearman": agg["deployed"]["spearman"],
        "deployed_spearman_ci": rng("deployed", "spearman"),
        "manager_spearman": agg["manager"]["spearman"],
        "manager_spearman_ci": rng("manager", "spearman"),
        "ceiling_spearman": agg["ceiling"]["spearman"],
        "ceiling_spearman_ci": rng("ceiling", "spearman"),
        "deployed_ndcg_ci": rng("deployed", "ndcg@25"),
        "share": share.get("mean"), "share_ci": share.get("ci95"),
    }


def eval_numbers():
    """Numbers for the About page, read from the evaluation report at startup.

    Returns None when the reports are not shipped with the deployment, so the
    page degrades to prose instead of showing stale typed-in figures.
    """
    p = ROOT / "reports" / "eval_results.json"
    if not p.exists():
        return None
    try:
        runs = json.loads(p.read_text()).get("runs", [])
    except (json.JSONDecodeError, OSError):
        return None
    if not runs:
        return None

    def mean(key, k):
        vals = [r["models"][key]["precision"][f"@{k}"] for r in runs if key in r.get("models", {})]
        return round(sum(vals) / len(vals), 3) if vals else None

    ab = ROOT / "reports" / "ablations.json"
    ci = None
    if ab.exists():
        try:
            ci = json.loads(ab.read_text())["rungs"]["target"]["ci25_mean"]
            ci = f"{ci[0]:.2f}-{ci[1]:.2f}"
        except (KeyError, ValueError, OSError):
            ci = None
    return {"seeds": len(runs),
            "manager_p10": mean("manager", 10), "manager_p25": mean("manager", 25),
            "ltr_p10": mean("ltr", 10), "ltr_p25": mean("ltr", 25),
            "rate_p10": mean("outcome", 10), "rate_p25": mean("outcome", 25),
            "deployed_p10": mean("outcome_count", 10), "deployed_p25": mean("outcome_count", 25),
            "deployed_ci": ci, **_bootstrap_numbers()}


def explanation_for(r):
    payload = pipeline.payload_for(r, STATE["trained"])
    exp, meta = explain_mod.explain(payload)
    check = explain_mod.verify(exp, payload)
    return payload, exp, check, meta


def sap_guard():
    key = request.headers.get("X-API-Key") or request.args.get("api_key")
    if key != SAP_API_KEY:
        return jsonify({"error": {"code": "401", "message": "missing or invalid X-API-Key"}}), 401
    return None


def create_draft(body):
    """Create one maintenance order draft (shared by the API and the UI)."""
    sid = body.get("segment_id")
    itype = body.get("intervention")
    r = row(sid)
    if r is None:
        return None, ("unknown segment_id", 400)
    if itype not in C.INTERVENTIONS:
        return None, ("unknown intervention", 400)
    key = body.get("idempotency_key")
    if key:
        existing = store.order_by_key(key)
        if existing:
            return existing, None
    spec = C.INTERVENTIONS[itype]
    cost = spec["cost_base"] + spec["cost_per_km"] * r["length_km"]
    days = spec["crew_days_per_km"] * r["length_km"] + 0.5
    teams = [c for c in C.CREWS if itype in c["skills"]] or C.CREWS
    team = body.get("team_id")
    team_name = next((c["name"] for c in C.CREWS if c["team_id"] == team), teams[0]["name"])
    team = team or teams[0]["team_id"]
    draft_id = "DRAFT-" + uuid.uuid4().hex[:10].upper()
    payload, _, check, _ = explanation_for(r)
    order = {
        "draft_id": draft_id,
        "segment_id": sid,
        "intervention": itype,
        "cost_egp": round(cost),
        "crew_days": round(days, 1),
        "team_id": team,
        "team_name": team_name,
        "status": "PENDING_APPROVAL",
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "rationale": body.get("rationale") or
                     f"{spec['label']} on {sid}: priority {r['score']:.0f}/100, "
                     f"{r['inc_12m']} incidents in 12 months, expected "
                     f"{payload['expected']['incidents_avoided']:.2f} incidents avoided.",
        "payload": {"risk_score": r["score"], "tier": r["tier"],
                    "explanation": [s["text"] for s in exp_sentences(payload)],
                    "grounding": check["claim_support_rate"],
                    "expected": payload["expected"],
                    "simulated": True},
        "idempotency_key": key,
    }
    store.insert_order(order)
    store.audit("order.draft_created", body.get("actor", "roadguard-agent"), draft_id,
                {"segment_id": sid, "intervention": itype, "cost_egp": order["cost_egp"],
                 "crew_days": order["crew_days"], "team_id": team})
    return order, None


def exp_sentences(payload):
    return explain_mod.deterministic_explain(payload)["sentences"]


def approve_draft(draft_id, approver, note=None):
    order = store.get_order(draft_id)
    if not order:
        return None, ("draft not found", 404)
    if order["status"] == "APPROVED":
        return order, None
    number = "4" + f"{random.randint(0, 10**7):07d}"
    store.update_order(draft_id, status="APPROVED", sap_order_number=number,
                       approved_by=approver, approved_at=datetime.now(timezone.utc).astimezone()
                       .isoformat(timespec="seconds"))
    store.audit("order.approved", approver, draft_id,
                {"sap_order_number": number, "segment_id": order["segment_id"],
                 "intervention": order["intervention"], "note": note})
    order.update({"status": "APPROVED", "sap_order_number": number, "approved_by": approver})
    return order, None


# --------------------------------------------------------------------------- #
# pages
# --------------------------------------------------------------------------- #
@app.route("/")
def index():
    rs = rows()
    map_payload = [{"id": r["segment_id"], "asset": r["asset_id"], "score": r["score"],
                    "tier": r["tier"], "name": r["name"], "km": r["length_km"],
                    "inc": r["inc_12m"], "geom": r["geometry"]} for r in rs]
    return render_template("index.html", rows=rs[:60], kpis=kpis(), map_data=map_payload,
                           effects=STATE["effects"], built_at=STATE["built_at"],
                           irap_summary=STATE.get("irap_summary", {}),
                           rail_crossings=sum(r.get("crossings", 0) for r in
                                              STATE["assets"].get("rail", {}).get("rows", [])))


@app.route("/segment/<sid>")
def segment(sid):
    r = row(sid)
    if r is None:
        return "Unknown segment", 404
    payload, exp, check, meta = explanation_for(r)
    ranked = sorted(r["components"].items(), key=lambda kv: -kv[1]["contribution"])
    series = [s["inc_month"] for s in STATE["world"]["snapshots"]
              if s["segment_id"] == sid][-24:]
    return render_template("segment.html", r=r, payload=payload, exp=exp, check=check,
                           meta=meta, comps=ranked, kpis=kpis(), series=series,
                           sap_key=SAP_API_KEY)


@app.route("/rail/<sid>")
def rail_segment(sid):
    for r in STATE["assets"].get("rail", {}).get("rows", []):
        if r["segment_id"] == sid:
            return render_template("rail_segment.html", r=r, kpis=kpis())
    return "Unknown rail segment", 404


@app.route("/plan")
def plan_page():
    return render_template("plan.html", rows=rows()[:40], kpis=kpis(),
                           effects=STATE["effects"], crews=C.CREWS,
                           budget=C.DEFAULT_BUDGET_EGP, crew_days=C.DEFAULT_CREW_DAYS)


@app.route("/orders")
def orders_page():
    return render_template("orders.html", orders=store.list_orders(), kpis=kpis(),
                           sap_key=SAP_API_KEY, live=SAP.maintenance_orders(top=8))


@app.route("/audit")
def audit_page():
    return render_template("audit.html", events=store.audit_rows(120),
                           chain=store.verify_chain(), kpis=kpis())


LANG_COOKIE = "roadguard_lang"


def current_lang():
    lang = request.cookies.get(LANG_COOKIE, "en")
    return lang if lang in i18n.LANGS else "en"


@app.context_processor
def inject_i18n():
    lang = current_lang()
    meta = i18n.lang_meta(lang)

    def t(text):
        return i18n.translate(text, lang)

    return {"sap_backend": STATE.get("sap_health", {}).get("backend", "mock"),
            "asset_types": [{"id": a.id, "label": a.label}
                            for a in asset_types.all_types()
                            if a.id in STATE.get("assets", {})],
            "selected_asset": selected_asset(),
            "current_asset": STATE.get("asset").id if STATE.get("asset") else "roads",
            "lang": lang, "dir": meta["dir"], "lang_label": meta["label"],
            "switch_label": meta["switch"], "switch_to": "ar" if lang == "en" else "en",
            "t": t}


@app.route("/lang/<code>")
def set_language(code):
    """Switch the interface language; the English version stays the default."""
    code = code if code in i18n.LANGS else "en"
    target = request.args.get("next") or request.referrer or "/"
    if target.startswith(request.host_url) is False and not target.startswith("/"):
        target = "/"
    resp = make_response(redirect(target))
    resp.set_cookie(LANG_COOKIE, code, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


@app.route("/compare")
def compare_page():
    p = ROOT / "reports" / "asset_comparison.json"
    data = json.loads(p.read_text()) if p.exists() else None
    q = ROOT / "reports" / "severity_weights.json"
    sev = json.loads(q.read_text()) if q.exists() else None
    return render_template("compare.html", comparison=data, severity=sev, kpis=kpis())


@app.route("/readiness")
def readiness_page():
    """Data readiness and the budget-priced plan: what the open data can and cannot support."""
    rp = ROOT / "data" / "readiness.json"
    pp = ROOT / "reports" / "plan.json"
    ready = json.loads(rp.read_text()) if rp.exists() else {"tests": [], "verdicts": []}
    plan = json.loads(pp.read_text()) if pp.exists() else {"plans": {}}
    budgets = sorted(plan.get("plans", {}).keys(), key=int)
    want = request.args.get("budget") or (budgets[0] if budgets else None)
    template = "readiness_ar.html" if current_lang() == "ar" else "readiness.html"
    return render_template(template, ready=ready, plan=plan, budgets=budgets,
                           chosen=want, sel=plan.get("plans", {}).get(want))


@app.route("/about")
def about_page():
    template = "about_ar.html" if current_lang() == "ar" else "about.html"
    return render_template(template, kpis=kpis(), eval_numbers=eval_numbers())


# --------------------------------------------------------------------------- #
# app API
# --------------------------------------------------------------------------- #
@app.route("/api/segments")
def api_segments():
    tier = request.args.get("tier")
    corridor = request.args.get("corridor")
    rs = rows()
    if tier:
        rs = [r for r in rs if r["tier"] == tier]
    if corridor:
        rs = [r for r in rs if r["name"] == corridor]
    return jsonify({"count": len(rs), "segments": [
        {k: r[k] for k in ("segment_id", "asset_id", "name", "district", "score", "tier",
                           "inc_12m", "pred_incidents_6m", "confidence", "length_km",
                           "missing_data")} for r in rs[:200]]})


@app.route("/api/segment/<sid>")
def api_segment(sid):
    r = row(sid)
    if r is None:
        return jsonify({"error": "unknown segment"}), 404
    payload, exp, check, meta = explanation_for(r)
    return jsonify({"segment": {k: r[k] for k in ("segment_id", "asset_id", "name", "score",
                                                  "tier", "components", "evidence",
                                                  "intervention", "confidence",
                                                  "missing_data", "pred_incidents_6m")},
                    "explanation": exp, "verification": check, "backend": meta})


@app.route("/api/plan", methods=["POST"])
def api_plan():
    body = request.get_json(force=True) or {}
    budget = float(body.get("budget", C.DEFAULT_BUDGET_EGP))
    crew_days = float(body.get("crew_days", C.DEFAULT_CREW_DAYS))
    method = body.get("method", "milp")
    run_id = "RUN-" + uuid.uuid4().hex[:8].upper()
    out = pipeline.plan(rows(), STATE["trained"], budget=budget, crew_days=crew_days, method=method)
    alt = pipeline.plan(rows(), STATE["trained"], budget=budget, crew_days=crew_days, method="ranked")
    store.save_plan_run({"run_id": run_id, "created_at": datetime.now(timezone.utc).astimezone()
                        .isoformat(timespec="seconds"), "budget": budget, "crew_days": crew_days,
                        "method": method, "n_orders": out["n_orders"],
                        "est_benefit": out["est_incidents_avoided"],
                        "payload": {"orders": [c["segment_id"] for c in out["orders"]]}})
    store.audit("plan.generated", body.get("actor", "roadguard-agent"), run_id,
                {"method": method, "budget": budget, "crew_days": crew_days,
                 "n_orders": out["n_orders"],
                 "est_incidents_avoided": out["est_incidents_avoided"]})
    for p in (out, alt):
        p["orders"] = [dict(c, name=row(c["segment_id"])["name"],
                            score=row(c["segment_id"])["score"]) for c in p["orders"]]
    return jsonify({"run_id": run_id, "plan": out, "ranked_baseline": alt,
                    "network_expected_incidents_6m": round(
                        sum(r["pred_incidents_6m"] for r in rows()), 1)})


@app.route("/api/orders/bulk", methods=["POST"])
def api_orders_bulk():
    body = request.get_json(force=True) or {}
    made = []
    for item in body.get("orders", []):
        order, err = create_draft({**item, "actor": body.get("actor", "roadguard-agent")})
        if order:
            made.append(order)
    return jsonify({"created": len(made), "orders": made})


@app.route("/api/orders/<draft_id>/approve", methods=["POST"])
def api_approve(draft_id):
    body = request.get_json(force=True) or {}
    order, err = approve_draft(draft_id, body.get("approved_by", "maintenance.manager"),
                               body.get("note"))
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify({"order": order})


@app.route("/api/orders/<draft_id>/reject", methods=["POST"])
def api_reject(draft_id):
    body = request.get_json(force=True) or {}
    order = store.get_order(draft_id)
    if not order:
        return jsonify({"error": "draft not found"}), 404
    store.update_order(draft_id, status="REJECTED", rejected_reason=body.get("reason", ""))
    store.audit("order.rejected", body.get("actor", "maintenance.manager"), draft_id,
                {"reason": body.get("reason", "")})
    return jsonify({"order": store.get_order(draft_id)})


@app.route("/api/audit/verify")
def api_audit_verify():
    return jsonify(store.verify_chain())


@app.route("/api/explain/<sid>")
def api_explain(sid):
    r = row(sid)
    if r is None:
        return jsonify({"error": "unknown segment"}), 404
    payload, exp, check, meta = explanation_for(r)
    return jsonify({"explanation": exp, "verification": check, "backend": meta})


# --------------------------------------------------------------------------- #
# mock SAP interface (simulated)
# --------------------------------------------------------------------------- #
@app.route("/sap/api/v1/$metadata")
def sap_metadata():
    guard = sap_guard()
    if guard:
        return guard
    health = SAP.health()
    return jsonify({
        "_simulated": health["backend"] == "mock",
        "_backend": health["backend"],
        "_note": ("RoadGuard mock SAP maintenance API. Not connected to any SAP system."
                  if health["backend"] == "mock" else
                  "Proxied to a real OData service. RoadGuard writes only draft orders."),
        "_health": health,
        "version": "v1",
        "entitySets": {
            "Assets": {"keys": ["AssetId"], "fields": ["AssetId", "FunctionalLocation",
                                                       "Corridor", "LengthKm", "HighwayClass"]},
            "MaintenanceOrderDrafts": {"keys": ["DraftId"], "actions": ["Approve", "Reject"]},
            "MaintenanceOrders": {"keys": ["OrderNumber"]},
            "Teams": {"keys": ["TeamId"]},
            "Materials": {"keys": ["MaterialId"]},
        },
    })


@app.route("/sap/api/v1/Assets")
def sap_assets():
    guard = sap_guard()
    if guard:
        return guard
    return jsonify(SAP.assets())


@app.route("/sap/api/v1/Teams")
def sap_teams():
    guard = sap_guard()
    if guard:
        return guard
    return jsonify(SAP.teams())


@app.route("/sap/api/v1/Materials")
def sap_materials():
    guard = sap_guard()
    if guard:
        return guard
    return jsonify(SAP.materials())


@app.route("/sap/api/v1/MaintenanceOrderDrafts", methods=["GET", "POST"])
def sap_drafts():
    guard = sap_guard()
    if guard:
        return guard
    if request.method == "GET":
        return jsonify({"value": store.list_orders()})
    body = request.get_json(force=True) or {}
    body.setdefault("idempotency_key", request.headers.get("Idempotency-Key"))
    body["actor"] = body.get("actor", "sap.integration")
    try:
        return jsonify(SAP.create_draft(body)), 201
    except sap_client.ODataError as exc:
        return jsonify({"error": {"code": "400", "message": str(exc)}}), 400


@app.route("/sap/api/v1/MaintenanceOrderDrafts('<draft_id>')/Approve", methods=["POST"])
def sap_approve(draft_id):
    guard = sap_guard()
    if guard:
        return guard
    body = request.get_json(force=True) or {}
    order, err = approve_draft(draft_id, body.get("approved_by", "maintenance.manager"),
                               body.get("note"))
    if err:
        return jsonify({"error": {"code": "404", "message": err[0]}}), err[1]
    return jsonify({"d": order})


@app.route("/sap/api/v1/MaintenanceOrders")
def sap_orders():
    guard = sap_guard()
    if guard:
        return guard
    return jsonify({"value": [o for o in store.list_orders() if o["status"] == "APPROVED"]})


@app.route("/api/sap/live-orders")
def sap_live_orders():
    """Read real maintenance orders from the configured SAP service (sandbox).

    Separate from the mock OData surface above on purpose: this one goes out to
    SAP, and reports which backend answered plus why, so nothing can claim a
    live connection it does not have.
    """
    return jsonify(SAP.maintenance_orders(top=10))


@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok", "segments": len(rows()), "built_at": STATE["built_at"]})


if __name__ == "__main__":
    store.init()
    build_state()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
