# RoadGuard AI - computer vision evaluation

**The images are synthetic.** They are rendered from procedural asphalt, crack, pothole, patch and lighting models. The pipeline (image -> features -> classifier -> condition -> risk score) is real; the numbers below measure whether the classifier recovers the condition that was rendered, not how it would perform on a real camera feed.

- Images: 1200 (840 train / 360 test), 96x96 px, 3 pavement classes, 2 lighting classes

## Pavement condition (GOOD / FAIR / POOR)

- Accuracy **63.9%** against a majority-class baseline of 46.1%
- Macro F1 **0.63**, mean absolute error **9.8 PCI points**
- Confusion matrix (rows = true, columns = predicted, order GOOD/FAIR/POOR): `[[42, 51, 0], [30, 115, 21], [0, 28, 73]]`

POOR pavement is detected reliably; GOOD and FAIR are confused, which is the expected failure mode of a texture-based detector on a 96 px frame.

## Lighting (LIT / UNLIT)

- Accuracy **98.9%** against a baseline of 54.4%
- Macro F1 **0.99**, mean confidence 0.96

Synthetic night frames make lighting close to separable once lamp structure is visible; a real feed with glare, rain and motion blur would be harder. Treat this as an upper bound.

## Effect on the risk score

- Replacing the inspection values with the vision output changes precision@25 from 0.20 to **0.20**
- Pavement class agreement with the inspection record: 74%; lighting agreement with the survey 73% and with the underlying lamp state 98%. The gap is real: the camera sees lamp structure, the survey measures illuminance, and a lamp that is present but dim reads differently to the two.
- Mean pavement confidence: 0.71

The vision output is a noisier observation than the inspection record it replaces, so the ranking does not improve at this accuracy; it is a wash. That is the honest result, and it is why the pipeline keeps the inspection value as a fallback and records which source produced each field.