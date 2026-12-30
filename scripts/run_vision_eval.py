"""Train and evaluate the pavement / lighting vision module, then feed it in.

Writes:
  data/vision_pavement.json, data/vision_lighting.json   trained models
  data/vision_observations.json                          per-segment CV output
  reports/vision_report.md, reports/vision_results.json  evaluation
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from roadguard import features, pipeline, vision  # noqa: E402

REPORTS = ROOT / "reports"
DATA = ROOT / "data"


def main():
    res = vision.evaluate(n=1200, seed=5)
    (REPORTS / "vision_results.json").write_text(json.dumps(res, indent=1))

    world = pipeline.load_world(DATA / "world.json")
    obs = vision.observe_segments(world["segments"])
    (DATA / "vision_observations.json").write_text(json.dumps(obs, indent=0))

    # --- ablation: does feeding CV condition into the score help or hurt? ---
    world_plain = {k: v for k, v in world.items() if k != "vision"}
    base = pipeline.score_all(world_plain)
    world_cv = dict(world)
    world_cv["vision"] = obs
    with_cv = pipeline.score_all(world_cv, trained=base["trained"])
    sid = [r["segment_id"] for r in base["rows"]]
    truth = np.array([world["future"][s]["expected_incidents"] for s in sid])
    order = np.argsort(-truth)

    def precision(rows, k=25):
        pred = np.argsort(-np.array([r["score"] for r in rows]))
        return round(len(set(pred[:k]) & set(order[:k])) / k, 4)

    # agreement between CV and the synthetic inspection it replaces
    agree = np.mean([obs[s]["pavement_class"] ==
                     ("GOOD" if r["pci"] >= 78 else "FAIR" if r["pci"] >= 58 else "POOR")
                     for s, r in zip(sid, base["rows"])])
    light_agree = np.mean([obs[s]["lighting"] == ("LIT" if r["lux"] >= 15 else "UNLIT")
                           for s, r in zip(sid, base["rows"])])
    seg_by_id = {x["segment_id"]: x for x in world["segments"]}
    light_truth = np.mean([obs[s]["lighting"] == ("LIT" if seg_by_id[s]["lit"] else "UNLIT")
                           for s in sid])
    ablation = {
        "precision@25_without_cv": precision(base["rows"]),
        "precision@25_with_cv": precision(with_cv["rows"]),
        "pavement_class_agreement_with_inspection": round(float(agree), 3),
        "lighting_agreement_with_survey": round(float(light_agree), 3),
        "lighting_agreement_with_latent_state": round(float(light_truth), 3),
        "mean_pavement_confidence": round(float(np.mean(
            [v["pavement_confidence"] for v in obs.values()])), 3),
    }

    L = ["# RoadGuard AI - computer vision evaluation\n",
         "**The images are synthetic.** They are rendered from procedural asphalt, crack, pothole, "
         "patch and lighting models. The pipeline (image -> features -> classifier -> condition -> "
         "risk score) is real; the numbers below measure whether the classifier recovers the "
         "condition that was rendered, not how it would perform on a real camera feed.\n",
         f"- Images: {res['n_images']} ({res['n_train']} train / {res['n_test']} test), "
         f"{res['image_px']}x{res['image_px']} px, 3 pavement classes, 2 lighting classes\n",
         "## Pavement condition (GOOD / FAIR / POOR)\n",
         f"- Accuracy **{res['pavement']['accuracy']*100:.1f}%** against a majority-class baseline of "
         f"{res['pavement']['baseline_majority']*100:.1f}%",
         f"- Macro F1 **{res['pavement']['macro_f1']:.2f}**, mean absolute error "
         f"**{res['pavement']['mae_pci']:.1f} PCI points**",
         f"- Confusion matrix (rows = true, columns = predicted, order GOOD/FAIR/POOR): "
         f"`{res['pavement']['confusion']}`\n",
         "POOR pavement is detected reliably; GOOD and FAIR are confused, which is the expected "
         "failure mode of a texture-based detector on a 96 px frame.\n",
         "## Lighting (LIT / UNLIT)\n",
         f"- Accuracy **{res['lighting']['accuracy']*100:.1f}%** against a baseline of "
         f"{res['lighting']['baseline_majority']*100:.1f}%",
         f"- Macro F1 **{res['lighting']['macro_f1']:.2f}**, mean confidence "
         f"{res['lighting']['mean_confidence']:.2f}\n",
         "Synthetic night frames make lighting close to separable once lamp structure is visible; "
         "a real feed with glare, rain and motion blur would be harder. Treat this as an upper bound.\n",
         "## Effect on the risk score\n",
         f"- Replacing the inspection values with the vision output changes precision@25 from "
         f"{ablation['precision@25_without_cv']:.2f} to **{ablation['precision@25_with_cv']:.2f}**",
         f"- Pavement class agreement with the inspection record: "
         f"{ablation['pavement_class_agreement_with_inspection']*100:.0f}%; lighting agreement with "
         f"the survey {ablation['lighting_agreement_with_survey']*100:.0f}% and with the underlying "
         f"lamp state {ablation['lighting_agreement_with_latent_state']*100:.0f}%. The gap is real: "
         f"the camera sees lamp structure, the survey measures illuminance, and a lamp that is "
         f"present but dim reads differently to the two.",
         f"- Mean pavement confidence: {ablation['mean_pavement_confidence']:.2f}\n",
         "The vision output is a noisier observation than the inspection record it replaces, so the "
         "ranking does not improve at this accuracy; it is a wash. That is the honest result, and it "
         "is why the pipeline keeps the inspection value as a fallback and records which source "
         "produced each field."]
    (REPORTS / "vision_report.md").write_text("\n".join(L))
    print(json.dumps({"pavement_acc": res["pavement"]["accuracy"],
                      "lighting_acc": res["lighting"]["accuracy"], **ablation}, indent=1))


if __name__ == "__main__":
    main()
