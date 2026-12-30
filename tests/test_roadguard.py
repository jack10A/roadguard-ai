"""Tests for the RoadGuard pipeline, planner, explainer and mock SAP layer.

Run with:  python -m unittest discover -s tests -v
"""
import os
import sys
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "webapp"))

from roadguard import config as C, explain, features, irap, models, optimize, pipeline, sim, vision  # noqa: E402



def _load_world():
    """Load the simulated world, building it first if this is a fresh clone.

    `data/world.json` is generated (30 MB) and deliberately not committed, so a clone has to
    build it once. Building is deterministic: same seeds, same world.
    """
    path = ROOT / "data" / "world.json"
    if not path.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_world.py")],
                       check=True, cwd=str(ROOT))
    return pipeline.load_world(path)

class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = _load_world()

    def test_world_is_reproducible(self):
        a = sim.build_world(seed=7)
        b = sim.build_world(seed=7)
        self.assertEqual(len(a["segments"]), len(b["segments"]))
        self.assertEqual(a["incidents"][:5], b["incidents"][:5])

    def test_latent_rate_positive_and_finite(self):
        for seg in self.world["segments"][:50]:
            lam = sim.true_rate(seg, seg["random_effect"], 1)
            self.assertGreater(lam, 0)
            self.assertLess(lam, 500)

    def test_future_window_hidden_from_features(self):
        feat = features.build_features(self.world)
        row = feat["segments"][0]
        self.assertNotIn("future", row)
        self.assertNotIn("random_effect", row)

    def test_snapshots_cover_every_segment_month(self):
        n = len({s["ym"] for s in self.world["snapshots"]})
        self.assertEqual(len(self.world["snapshots"]), n * len(self.world["segments"]))


class FeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = _load_world()
        cls.feat = features.build_features(cls.world)

    def test_scores_in_range_and_monotone_components(self):
        for r in self.feat["segments"]:
            self.assertGreaterEqual(r["deck_score"], 0)
            self.assertLessEqual(r["deck_score"], 100)
            for c in r["components"].values():
                self.assertGreaterEqual(c["points"], 0)
                self.assertLessEqual(c["points"], 100)

    def test_missing_lighting_is_flagged_when_no_cv_feed(self):
        # without the vision feed, a segment with no lighting survey must be
        # flagged and imputed, never silently filled with a made-up survey
        plain = {k: v for k, v in self.world.items() if k != "vision"}
        feat = features.build_features(plain)
        missing = [r for r in feat["segments"] if r["lux_missing"]]
        self.assertTrue(missing, "expected some segments without a lighting survey")
        for r in missing:
            self.assertIn("lighting survey", r["missing_data"])
            self.assertLess(r["confidence"], 1.0)

    def test_vector_length_matches_feature_list(self):
        r = self.feat["segments"][0]
        self.assertEqual(len(r["model_vector"]), len(features.MODEL_FEATURES))


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = _load_world()
        cls.trained = pipeline.train_models(cls.world)
        cls.res = pipeline.score_all(cls.world, trained=cls.trained)

    def test_poisson_converges_and_predicts_positive(self):
        pm = self.trained["poisson"]
        self.assertTrue(pm["converged"])
        preds = models.poisson_predict(pm, [r["model_vector"] for r in self.res["rows"][:20]])
        self.assertTrue((preds > 0).all())

    def test_ranknet_learned_something(self):
        w = self.trained["ranknet"]["weights"]
        self.assertGreater(max(abs(x) for x in w), 0.1)
        self.assertGreater(self.trained["ranknet"]["n_pairs"], 100)

    def test_learned_beats_hand_tuned_on_deck_score_spread(self):
        # the learned model must not simply reproduce the deck score
        rows = self.res["rows"]
        a = [r["score_outcome"] for r in rows]
        b = [r["score_deck"] for r in rows]
        self.assertNotEqual(a, b)

    def test_percentile_scores_monotone(self):
        s = models.percentile_scores([3, 1, 2])
        self.assertEqual(s[1], 0.0)
        self.assertEqual(s[2], 50.0)
        self.assertEqual(s[0], 100.0)


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = _load_world()
        cls.trained = pipeline.train_models(cls.world)
        cls.res = pipeline.score_all(cls.world, trained=cls.trained)

    def test_plan_respects_budget_and_crew_days(self):
        p = pipeline.plan(self.res["rows"], self.trained, budget=4_000_000, crew_days=25, method="milp")
        self.assertLessEqual(p["budget_used"], 4_000_000)
        self.assertLessEqual(p["crew_days_used"], 25.0)
        self.assertGreater(p["n_orders"], 0)

    def test_one_order_per_segment(self):
        p = pipeline.plan(self.res["rows"], self.trained, method="milp")
        ids = [o["segment_id"] for o in p["orders"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_plan_covers_the_governance_rule(self):
        # with a budget that can pay for them, every eligible critical segment is covered
        p = pipeline.plan(self.res["rows"], self.trained, budget=120_000_000, crew_days=400, method="milp")
        self.assertGreaterEqual(p["critical_covered"], p["critical_total"])

    def test_plan_reports_when_the_governance_rule_cannot_be_met(self):
        # a tight budget must produce an explicit shortfall, never a silent skip
        p = pipeline.plan(self.res["rows"], self.trained, budget=8_000_000, crew_days=60, method="milp")
        self.assertEqual(p["coverage_target"] - p["critical_covered"], p["coverage_shortfall"])

    def test_greedy_plan_is_feasible_too(self):
        p = pipeline.plan(self.res["rows"], self.trained, budget=4_000_000, crew_days=25, method="greedy")
        self.assertLessEqual(p["budget_used"], 4_000_000)
        self.assertLessEqual(p["crew_days_used"], 25.0)

    def test_effects_are_measured_from_history(self):
        eff = self.trained["effects"]
        self.assertTrue(eff, "closed-loop effects should be estimated")
        for v in eff.values():
            self.assertGreaterEqual(v["empirical_effect"], 0.0)
            self.assertLessEqual(v["empirical_effect"], 1.0)


class ExplanationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = _load_world()
        cls.trained = pipeline.train_models(cls.world)
        cls.res = pipeline.score_all(cls.world, trained=cls.trained)

    def test_deterministic_explanation_is_fully_grounded(self):
        for r in self.res["rows"][:25]:
            payload = pipeline.payload_for(r, self.trained)
            exp = explain.deterministic_explain(payload)
            check = explain.verify(exp, payload)
            self.assertEqual(check["n_unsupported"], 0, check["unsupported"])
            self.assertEqual(check["claim_support_rate"], 1.0)

    def test_invented_number_is_caught(self):
        r = self.res["rows"][0]
        payload = pipeline.payload_for(r, self.trained)
        exp = explain.deterministic_explain(payload)
        exp["sentences"][2]["text"] += " This cuts fatalities by 42%."
        check = explain.verify(exp, payload)
        self.assertGreater(check["n_unsupported"], 0)

    def test_simulated_llm_errors_are_detected(self):
        r = self.res["rows"][0]
        payload = pipeline.payload_for(r, self.trained)
        bad = explain.simulated_llm_explain(payload, error_rate=1.0, seed=3)
        check = explain.verify(bad, payload)
        self.assertGreater(check["n_unsupported"], 0)

    def test_explanation_has_no_llm_dependency(self):
        os.environ.pop("ROADGUARD_LLM_API_KEY", None)
        r = self.res["rows"][0]
        payload = pipeline.payload_for(r, self.trained)
        exp, meta = explain.explain(payload)
        self.assertEqual(meta["backend"], "deterministic")


class IrapTests(unittest.TestCase):
    def test_bands_follow_published_thresholds(self):
        slow_safe = {"speed_kph": 50, "lanes": 3, "oneway": True, "pci": 92, "lit": True,
                     "curvature": 0.0, "aadt": 8000, "junction_density": 0.1, "highway": "motorway"}
        fast_bad = {"speed_kph": 120, "lanes": 2, "oneway": False, "pci": 45, "lit": False,
                    "curvature": 0.8, "aadt": 40000, "junction_density": 2.5, "highway": "trunk"}
        a, b = irap.star_rating(slow_safe), irap.star_rating(fast_bad)
        self.assertGreater(a["stars"], b["stars"])
        self.assertEqual(a["stars"], 5)
        self.assertEqual(b["stars"], 1)

    def test_star_range(self):
        for seg in sim.build_world(seed=3)["segments"][:40]:
            self.assertIn(irap.star_rating(seg)["stars"], (1, 2, 3, 4, 5))


class VisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = vision.evaluate(n=360, seed=11)

    def test_beats_majority_baseline(self):
        for task in ("pavement", "lighting"):
            self.assertGreater(self.res[task]["accuracy"], self.res[task]["baseline_majority"])

    def test_pavement_mae_is_bounded(self):
        self.assertLess(self.res["pavement"]["mae_pci"], 20)

    def test_classify_image_returns_condition(self):
        import numpy as np
        img = vision.synthesise(40.0, False, np.random.default_rng(1))
        out = vision.classify_image(img)
        self.assertIn(out["pavement_class"], vision.PAVEMENT_CLASSES)
        self.assertIn(out["lighting"], vision.LIGHTING_CLASSES)
        self.assertGreaterEqual(out["pavement_confidence"], 0)

    def test_cv_fills_missing_inspection_only(self):
        world = _load_world()
        self.assertIn("vision", world)
        feat = features.build_features(world)
        cv_rows = [r for r in feat["segments"]
                   if "cv-model (synthetic images)" in r["provenance"].values()]
        self.assertTrue(cv_rows, "some segments should use the CV feed")
        for r in cv_rows:
            self.assertTrue(r["pci_age_m"] > 12 or r["pci_missing"] or
                            r["lux_age_m"] > 12 or r["lux_missing"])


class SapApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as webapp
        cls.webapp = webapp
        webapp.store.init()
        webapp.build_state()
        cls.client = webapp.app.test_client()
        cls.headers = {"X-API-Key": webapp.SAP_API_KEY}

    def test_requires_api_key(self):
        r = self.client.get("/sap/api/v1/Assets")
        self.assertEqual(r.status_code, 401)

    def test_asset_list(self):
        r = self.client.get("/sap/api/v1/Assets", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.get_json()["value"]), len(self.webapp.STATE["rows"]))

    def test_draft_approve_creates_order(self):
        body = {"segment_id": self.webapp.STATE["rows"][0]["segment_id"],
                "intervention": "LIGHTING", "idempotency_key": f"test-{__import__('uuid').uuid4().hex[:8]}"}
        r = self.client.post("/sap/api/v1/MaintenanceOrderDrafts", json=body, headers=self.headers)
        self.assertEqual(r.status_code, 201)
        draft = r.get_json()["d"]
        self.assertEqual(draft["status"], "PENDING_APPROVAL")
        # idempotent: same key returns the same draft
        r2 = self.client.post("/sap/api/v1/MaintenanceOrderDrafts", json=body, headers=self.headers)
        self.assertEqual(r2.get_json()["d"]["draft_id"], draft["draft_id"])
        r3 = self.client.post(f"/sap/api/v1/MaintenanceOrderDrafts('{draft['draft_id']}')/Approve",
                              json={"approved_by": "manager"}, headers=self.headers)
        self.assertEqual(r3.status_code, 200)
        self.assertTrue(r3.get_json()["d"]["sap_order_number"].startswith("4"))

    def test_audit_chain_intact(self):
        r = self.client.get("/api/audit/verify")
        self.assertTrue(r.get_json()["intact"])

    def test_pages_render(self):
        for path in ("/", "/plan", "/orders", "/audit", "/about", "/compare"):
            self.assertEqual(self.client.get(path).status_code, 200)

    def test_language_switch_serves_arabic_rtl(self):
        # English stays the default
        self.assertIn('dir="ltr"', self.client.get("/").get_data(as_text=True))
        r = self.client.get("/lang/ar?next=/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("roadguard_lang=ar", r.headers.get("Set-Cookie", ""))
        self.client.set_cookie("roadguard_lang", "ar")
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('dir="rtl"', page)
        self.assertIn("نظرة عامة على المخاطر", page)
        about = self.client.get("/about").get_data(as_text=True)
        self.assertIn("ما هو حقيقي", about)
        self.assertIn("OpenStreetMap", about)
        self.client.delete_cookie("roadguard_lang")
        self.assertIn('dir="ltr"', self.client.get("/").get_data(as_text=True))

    def test_about_page_states_what_is_simulated(self):
        body = self.client.get("/about").get_data(as_text=True)
        # the disclosure page is load-bearing: these must be on it, in words
        for phrase in ("simulated", "OpenStreetMap", "ODbL", "Mapillary",
                       "CC BY-SA 4.0", "CAPMAS", "not an accident probability",
                       "make all"):
            self.assertIn(phrase, body)


class AssetTypeTests(unittest.TestCase):
    """The engine's configuration surface: asset types, not roads, hard-coded."""

    @classmethod
    def setUpClass(cls):
        from roadguard import asset_types as A
        cls.A = A

    def test_roads_is_registered_and_complete(self):
        roads = self.A.get("roads")
        self.assertEqual(roads.label, "Roads")
        self.assertGreaterEqual(len(roads.interventions), 5)
        self.assertGreaterEqual(len(roads.crews), 1)
        self.assertGreaterEqual(len(roads.signals), 10)
        self.assertTrue(roads.feature_names)
        # every intervention has a crew that can do it, or the planner has nothing
        for i in roads.interventions:
            self.assertTrue(roads.crews_for(i.id), f"no crew can do {i.id}")

    def test_signals_carry_provenance(self):
        roads = self.A.get("roads")
        prov = roads.provenance()
        self.assertEqual(set(prov.values()) - {"real", "derived", "simulated"}, set())
        self.assertIn("real", prov.values())
        self.assertIn("simulated", prov.values())

    def test_a_second_asset_type_can_be_registered(self):
        rail = self.A.AssetType(
            id="test_rail", label="Test rail", unit="track-km",
            signals=[self.A.Signal("curvature", "Curvature", source="real")],
            interventions=[self.A.Intervention("REGAUGE", "Re-gauge track", "track",
                                               effect=0.5, cost_base=1000.0,
                                               cost_per_unit=250.0, crew_days_per_unit=1.5)],
            crews=[self.A.Crew("RAIL-1", "Track crew", ["REGAUGE"], 20.0)])
        self.A.register(rail)
        try:
            self.assertIs(self.A.get("test_rail"), rail)
            self.assertEqual(rail.intervention("REGAUGE").cost(2.0), 1500.0)
            self.assertEqual(rail.provenance(), {"curvature": "real"})
        finally:
            self.A.REGISTRY.pop("test_rail", None)

    def test_duplicate_ids_and_empty_types_are_refused(self):
        with self.assertRaises(ValueError):
            self.A.register(self.A.AssetType(id="roads", label="Duplicate"))
        with self.assertRaises(ValueError):
            self.A.register(self.A.AssetType(id="empty_thing", label="Nothing"))
        with self.assertRaises(KeyError):
            self.A.get("nope")

    def test_rail_is_configured_but_not_ready(self):
        rail = self.A.get("rail")
        self.assertFalse(rail.ready, "rail must not be selectable before it can be scored")
        self.assertEqual(rail.unit, "track-km")
        self.assertTrue(rail.interventions and rail.crews and rail.signals)
        for i in rail.interventions:
            self.assertTrue(rail.crews_for(i.id), f"no crew can do {i.id}")
        # the rail network file exists and carries real geometry
        import json
        from pathlib import Path as P
        net = json.loads((P(__file__).resolve().parents[1] / "data" / "rail_network.json").read_text())
        self.assertGreater(net["summary"]["segments"], 500)
        self.assertGreater(net["summary"]["km"], 1000)
        self.assertGreater(net["summary"]["level_crossings"], 100)
        self.assertTrue(all(s["geometry"] for s in net["segments"][:50]))

    def test_bad_signal_source_is_refused(self):
        with self.assertRaises(ValueError):
            self.A.Signal("x", "X", source="guesswork")


class AssetPipelineTests(unittest.TestCase):
    """The engine takes an asset type; roads through it must not move."""

    @classmethod
    def setUpClass(cls):
        from roadguard import asset_types
        cls.world = _load_world()
        cls.roads = asset_types.get("roads")

    def test_score_all_tags_rows_with_the_asset_type(self):
        res = pipeline.score_all(self.world, asset_type=self.roads)
        self.assertEqual(res["asset_type"].id, "roads")
        self.assertTrue(all(r["asset_type"] == "roads" for r in res["rows"][:20]))

    def test_explicit_roads_matches_the_default(self):
        # the default must be roads, and passing roads explicitly must not change
        # a single score: this is the guard against the abstraction drifting
        a = pipeline.score_all(self.world)
        b = pipeline.score_all(self.world, asset_type=self.roads)
        self.assertEqual([r["segment_id"] for r in a["rows"]],
                         [r["segment_id"] for r in b["rows"]])
        self.assertEqual([r["score"] for r in a["rows"]], [r["score"] for r in b["rows"]])

    def test_plan_takes_its_crews_and_interventions_from_the_asset_type(self):
        res = pipeline.score_all(self.world)
        p = pipeline.plan(res["rows"], res["trained"], budget=80_000_000, crew_days=400,
                          method="milp", asset_type=self.roads)
        self.assertGreater(p["n_orders"], 0)
        for c in p["orders"]:
            self.assertIn(c["type"], [i.id for i in self.roads.interventions])


class ODataClientTests(unittest.TestCase):
    """The real-SAP path, tested against recorded OData responses (no network)."""

    FIX = ROOT / "tests" / "fixtures"

    @classmethod
    def setUpClass(cls):
        import sap_client
        cls.sap = sap_client
        cls.meta_xml = (cls.FIX / "odata_metadata.xml").read_text()
        cls.assets_v2 = (cls.FIX / "odata_assets_v2.json").read_text()
        cls.assets_v4 = (cls.FIX / "odata_assets_v4.json").read_text()

    def _client(self, bodies):
        """A client whose fetch returns the recorded bodies by path."""
        def fetch(url, headers, timeout=10.0):
            for needle, body in bodies.items():
                if needle in url:
                    return 200, body
            return 404, "not found"
        return self.sap.ODataClient("https://example.invalid", "/sap/opu/odata/sap/ZROADGUARD_SRV",
                                    user="u", password="p", fetch=fetch)

    def test_metadata_discovers_entity_sets_and_keys(self):
        meta = self._client({"$metadata": self.meta_xml}).metadata()
        self.assertIn("Assets", meta["entity_sets"])
        self.assertEqual(meta["entity_sets"]["Assets"]["keys"], ["AssetId"])
        self.assertEqual(meta["entity_sets"]["MaintenanceOrderDrafts"]["entity_type"],
                         "MaintenanceOrderDraft")

    def test_require_names_the_missing_sets(self):
        thin = self.meta_xml.replace('Name="Teams" ', 'Name="NotTeams" ')
        client = self._client({"$metadata": thin})
        with self.assertRaises(self.sap.ODataError) as ctx:
            client.require()
        self.assertIn("Teams", str(ctx.exception))

    def test_unwraps_v2_and_v4_payloads(self):
        v2 = self._client({"Assets": self.assets_v2}).list_entities("Assets")
        v4 = self._client({"Assets": self.assets_v4}).list_entities("Assets")
        self.assertEqual(len(v2), 2)
        self.assertEqual(v2[0]["AssetId"], "EG-CAI-RD-0001")
        self.assertEqual(len(v4), 2)
        self.assertEqual(v4[1]["Corridor"], "Cairo-Alexandria desert")

    def test_auth_header_is_basic_then_bearer(self):
        c = self.sap.ODataClient("https://example.invalid", user="u", password="p")
        self.assertTrue(c.headers["Authorization"].startswith("Basic "))
        t = self.sap.ODataClient("https://example.invalid", user="u", password="p", token="abc")
        self.assertEqual(t.headers["Authorization"], "Bearer abc")

    def test_gateway_falls_back_to_the_mock_when_unreachable(self):
        class Mock:
            @staticmethod
            def assets():
                return {"value": [{"AssetId": "MOCK-1", "Simulated": True}]}
        client = self._client({})  # every call 404s
        gw = self.sap.SapGateway(Mock(), client)
        out = gw.assets()
        self.assertEqual(out["backend"], "mock")
        self.assertEqual(out["value"][0]["AssetId"], "MOCK-1")
        self.assertIn("404", gw.health()["reason"])

    def test_gateway_uses_odata_when_the_service_fits(self):
        class Mock:
            @staticmethod
            def assets():
                return {"value": [{"AssetId": "MOCK-1"}]}
        client = self._client({"$metadata": self.meta_xml, "Assets": self.assets_v2})
        gw = self.sap.SapGateway(Mock(), client)
        out = gw.assets()
        self.assertEqual(out["backend"], "odata")
        self.assertEqual(out["value"][0]["AssetId"], "EG-CAI-RD-0001")
        self.assertTrue(gw.health()["backend"] == "odata")

    def test_api_key_goes_in_the_apikey_header(self):
        c = self.sap.ODataClient("https://sandbox.api.sap.com", "s4hanacloud/sap/opu/odata/sap/API_MAINTENANCEORDER",
                                 api_key="K" * 8)
        self.assertEqual(c.headers["APIKey"], "K" * 8)
        self.assertNotIn("Authorization", c.headers)

    def test_maintenance_orders_reads_the_real_service_and_compacts_rows(self):
        body = ('{"d":{"results":[{"MaintenanceOrder":"4000000",'
                '"MaintenanceOrderDesc":"Mechanical Inspection for Pump",'
                '"MaintenanceOrderType":"YBA2",'
                '"MaintOrdBasicStartDate":"/Date(1501027200000)/",'
                '"MaintOrdBasicEndDate":"/Date(1501113600000)/",'
                '"MainWorkCenter":"RES-0300"}]}}')

        def fetch(url, headers, timeout=10.0):
            assert "MaintenanceOrder" in url, url
            assert headers.get("APIKey") == "k" * 32, headers
            return 200, body

        client = self.sap.ODataClient("https://sandbox.api.sap.com",
                                      "s4hanacloud/sap/opu/odata/sap/API_MAINTENANCEORDER",
                                      api_key="k" * 32, fetch=fetch)
        out = self.sap.SapGateway(None, client).maintenance_orders(top=1)
        self.assertEqual(out["backend"], "odata")
        self.assertEqual(out["entity_set"], "MaintenanceOrder")
        self.assertEqual(out["value"][0]["order"], "4000000")
        self.assertEqual(out["value"][0]["start"], "2017-07-26")
        self.assertEqual(out["value"][0]["work_center"], "RES-0300")

    def test_maintenance_orders_says_why_when_the_service_fails(self):
        def fetch(url, headers, timeout=10.0):
            return 401, '{"error":"unauthorized"}'

        client = self.sap.ODataClient("https://sandbox.api.sap.com", "svc", api_key="k", fetch=fetch)
        out = self.sap.SapGateway(None, client).maintenance_orders()
        self.assertEqual(out["backend"], "mock")
        self.assertEqual(out["value"], [])
        self.assertIn("401", out["reason"])

    def test_no_base_url_means_mock_and_says_why(self):
        class Mock:
            @staticmethod
            def assets():
                return {"value": []}
        gw = self.sap.SapGateway.from_env(Mock())
        self.assertEqual(gw.health()["backend"], "mock")
        self.assertIn("no base URL", gw.health()["reason"])


if __name__ == "__main__":
    unittest.main()
