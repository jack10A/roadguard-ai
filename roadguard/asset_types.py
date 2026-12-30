"""Asset types: the engine's configuration surface.

The engine should not know what a road is. An asset type is a bundle of:

  * segments        - the linear assets, with geometry and attributes
  * signals         - the observable fields that can predict failure, each
                      labelled real, derived or simulated
  * interventions   - what can be done, with cost, crew days and an effect
  * crews           - who can do it, and with which skills
  * materials       - what it consumes (optional)
  * feature_names   - the signals the scoring model consumes, in order
  * truth           - how the hidden future is generated for evaluation
  * scorer          - how a segment is scored for ranking

Roads are asset type #1 and are built from the existing config, so nothing
about the road pipeline changes. A second asset type (rail, then water or
power) registers itself the same way, and the pipeline, the planner, the
explainer and the evaluation are meant to run over whichever type is selected.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


@dataclass(frozen=True)
class Signal:
    """One observable input. `source` is the provenance label shown in the UI."""
    name: str
    label: str
    unit: str = ""
    source: str = "simulated"          # real | derived | simulated
    provenance_key: Optional[str] = None

    def __post_init__(self):
        if self.source not in ("real", "derived", "simulated"):
            raise ValueError(f"signal {self.name}: unknown source {self.source!r}")


@dataclass(frozen=True)
class Intervention:
    """A treatment: what it fixes, what it costs, how much it helps."""
    id: str
    label: str
    fixes: str
    effect: float
    cost_base: float
    cost_per_unit: float
    crew_days_per_unit: float

    def cost(self, length: float) -> float:
        return self.cost_base + self.cost_per_unit * length

    def crew_days(self, length: float) -> float:
        return self.crew_days_per_unit * length


@dataclass(frozen=True)
class Crew:
    team_id: str
    name: str
    skills: List[str]
    capacity_days: float


@dataclass
class AssetType:
    """Everything the engine needs to prioritise one kind of linear asset."""
    id: str
    label: str
    unit: str = "km"
    signals: List[Signal] = field(default_factory=list)
    interventions: List[Intervention] = field(default_factory=list)
    crews: List[Crew] = field(default_factory=list)
    materials: List[Dict[str, Any]] = field(default_factory=list)
    feature_names: List[str] = field(default_factory=list)
    segments_path: Optional[str] = None
    truth: Optional[Callable[..., Any]] = None
    scorer: Optional[Callable[..., Any]] = None
    # ready = the engine can score it end to end (segments, truth and scorer all
    # present). A type that is only configured must not appear as selectable.
    ready: bool = False

    # -- lookups ---------------------------------------------------------
    def intervention(self, iid: str) -> Intervention:
        for i in self.interventions:
            if i.id == iid:
                return i
        raise KeyError(f"{self.id}: no intervention {iid!r}")

    def signal(self, name: str) -> Signal:
        for s in self.signals:
            if s.name == name:
                return s
        raise KeyError(f"{self.id}: no signal {name!r}")

    def crews_for(self, intervention_id: str) -> List[Crew]:
        return [c for c in self.crews if intervention_id in c.skills]

    def provenance(self) -> Dict[str, str]:
        """signal name -> real | derived | simulated, for the disclosure page."""
        return {s.name: s.source for s in self.signals}

    def summary(self) -> Dict[str, Any]:
        return {"id": self.id, "label": self.label, "unit": self.unit,
                "signals": len(self.signals), "interventions": len(self.interventions),
                "crews": len(self.crews),
                "real_signals": sum(1 for s in self.signals if s.source == "real")}


REGISTRY: Dict[str, AssetType] = {}


def register(asset_type: AssetType, replace: bool = False) -> AssetType:
    """Add an asset type to the registry, refusing to clobber one silently."""
    if not asset_type.id:
        raise ValueError("asset type needs an id")
    if asset_type.id in REGISTRY and not replace:
        raise ValueError(f"asset type {asset_type.id!r} is already registered")
    if not asset_type.interventions:
        raise ValueError(f"asset type {asset_type.id!r} has no interventions")
    REGISTRY[asset_type.id] = asset_type
    return asset_type


def get(asset_type_id: str) -> AssetType:
    try:
        return REGISTRY[asset_type_id]
    except KeyError:
        raise KeyError(f"unknown asset type {asset_type_id!r}; "
                       f"registered: {', '.join(sorted(REGISTRY)) or 'none'}")


def all_types() -> List[AssetType]:
    return [REGISTRY[k] for k in sorted(REGISTRY)]


# --------------------------------------------------------------------------- #
# asset type #1: roads, built from the existing configuration
# --------------------------------------------------------------------------- #
ROAD_SIGNALS = [
    Signal("incidents", "Incident history", "incidents", "simulated", "incidents"),
    Signal("pavement", "Pavement condition (PCI)", "PCI", "simulated", "pavement_condition"),
    Signal("lighting", "Street lighting", "lux", "simulated", "lit"),
    Signal("geometry", "Curvature", "deg/100m", "real", "geometry"),
    Signal("aadt", "Traffic volume", "veh/day", "real", "aadt"),
    Signal("truck_share", "Truck share", "share", "real", "truck_share"),
    Signal("junctions", "Junction density", "per km", "simulated", "junction_density"),
    Signal("speed", "Operating speed", "km/h", "real", "speed_kph"),
    Signal("backlog", "Maintenance backlog", "months", "simulated", "costs"),
    Signal("drainage", "Drainage", "index", "simulated", "drainage"),
    Signal("fog", "Fog exposure", "index", "simulated", "fog_index"),
    Signal("highway_class", "Road class", "class", "real", "highway_class"),
]


def roads() -> AssetType:
    """Roads as an asset type. Reads the existing config so behaviour is unchanged."""
    from . import config as C, features

    interventions = [Intervention(id=k, label=v["label"], fixes=v["fixes"], effect=v["effect"],
                                  cost_base=v["cost_base"], cost_per_unit=v["cost_per_km"],
                                  crew_days_per_unit=v["crew_days_per_km"])
                     for k, v in C.INTERVENTIONS.items()]
    crews = [Crew(team_id=c["team_id"], name=c["name"], skills=list(c["skills"]),
                  capacity_days=c["capacity_days"]) for c in C.CREWS]
    return AssetType(id="roads", label="Roads", unit="km", signals=ROAD_SIGNALS,
                     interventions=interventions, crews=crews,
                     materials=list(C.MATERIALS),
                     feature_names=list(features.MODEL_FEATURES),
                     segments_path="data/network_national.json", ready=True)


# --------------------------------------------------------------------------- #
# asset type #2: railways
# --------------------------------------------------------------------------- #
RAIL_SIGNALS = [
    Signal("incidents", "Train accident history", "accidents", "simulated", "incidents"),
    Signal("track_condition", "Track condition (TQI proxy)", "index", "simulated", "pavement_condition"),
    Signal("curvature", "Curvature", "index", "derived", "geometry"),
    Signal("level_crossings", "Level crossings per km", "per km", "derived", "junction_density"),
    Signal("speed", "Line speed", "km/h", "real", "speed_kph"),
    Signal("freight_share", "Freight share", "share", "simulated", "truck_share"),
    Signal("tracks", "Track count (single/double)", "count", "real", "lanes"),
    Signal("electrified", "Electrification", "yes/no", "real", "lit"),
    Signal("station_km", "Distance to nearest station", "km", "derived", "junctions"),
    Signal("usage", "Line usage (main/industrial)", "class", "real", "highway_class"),
    Signal("gauge", "Track gauge", "mm", "real", "geometry"),
    Signal("structure", "Bridges and tunnels", "count", "real", "geometry"),
]

RAIL_INTERVENTIONS = [
    Intervention("TRACK_RENEWAL", "Track renewal (rail and sleepers)", "track_condition",
                 effect=0.70, cost_base=2_000_000, cost_per_unit=9_000_000, crew_days_per_unit=8.0),
    Intervention("TAMPING", "Tamping and geometry correction", "track_condition",
                 effect=0.28, cost_base=400_000, cost_per_unit=900_000, crew_days_per_unit=1.8),
    Intervention("RAIL_GRINDING", "Rail grinding", "track_condition",
                 effect=0.18, cost_base=300_000, cost_per_unit=1_200_000, crew_days_per_unit=1.2),
    Intervention("BALLAST_CLEANING", "Ballast cleaning and drainage", "track_condition",
                 effect=0.22, cost_base=600_000, cost_per_unit=2_500_000, crew_days_per_unit=2.6),
    Intervention("CROSSING_UPGRADE", "Level crossing upgrade (barriers, lights, sightlines)",
                 "level_crossings", effect=0.65, cost_base=1_500_000, cost_per_unit=250_000,
                 crew_days_per_unit=2.0),
]

RAIL_CREWS = [
    Crew("RAIL-TRACK-1", "Track renewal gang", ["TRACK_RENEWAL", "BALLAST_CLEANING"], 30.0),
    Crew("RAIL-TAMP-1", "Tamping machine crew", ["TAMPING", "RAIL_GRINDING"], 24.0),
    Crew("RAIL-SIGNAL-1", "Signalling and crossings team", ["CROSSING_UPGRADE", "TAMPING"], 20.0),
]


def rail() -> AssetType:
    """Railways: real geometry and tags from OSM, simulated condition and history.

    Not `ready` until the rail simulation and scorer exist; the app only offers
    ready asset types for selection, so a configured-but-unbuilt type cannot be
    picked and fail.
    """
    return AssetType(id="rail", label="Railways", unit="track-km", signals=RAIL_SIGNALS,
                     interventions=RAIL_INTERVENTIONS, crews=RAIL_CREWS,
                     feature_names=[s.name for s in RAIL_SIGNALS],
                     segments_path="data/rail_network.json", ready=False)


register(roads())
register(rail())
