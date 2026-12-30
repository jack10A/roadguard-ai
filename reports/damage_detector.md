# Egyptian road-damage dataset: does it fix the camera path?

Dataset: `Hanno100/RoadDamageDetection-Egypt` on HuggingFace. 3,566 images at
640x640, YOLOv8 labels, two classes (Crack, Pothole), splits 2,851 / 357 / 356.
The dataset's own `data.yaml` states CC BY 4.0; the HuggingFace card says
Apache-2.0. Either licence allows reuse with attribution.

## How it was trained

There is no PyTorch in this environment, so the detector is a patch classifier:
crops containing an annotated box are positives, crops that avoid every box are
negatives, features are the same texture/crack statistics the vision module
already uses, and a frame is scored by sliding the classifier over its road band.
Honest description: a detector with a sliding-window localiser, not a one-shot
object detector.

An important detail found on the way: features must be computed at 192x192, not
96x96. At 96 a crack is one or two pixels wide and disappears in the resize - the
first attempt scored zero recall for exactly that reason.

## Results

| Test | Accuracy | Balanced | Recall (damage) | Precision |
|---|---|---|---|---|
| Dataset valid split (used to pick regularisation) | 0.693 | - | - | - |
| Dataset test split (held out) | 0.468 | - | 0.481 | - |
| **Our 240 hand-labelled Mapillary frames** | **0.182** | **0.473** | 0.909 | 0.159 |
| Current in-domain binary classifier, same frames (in-sample: it trained on them) | 0.879 | 0.758 | 0.576 | 0.655 |

The dataset's own test split fails too (0.468), which is the first warning: its
train, valid and test sets are different sources (still frames named `Egypt_*`
against phone and WhatsApp video frames), so even within the dataset the model
does not carry across.

On our frames it is at chance and biased: it calls almost everything damaged
(recall 0.909, precision 0.159), so its balanced accuracy sits at 0.47.

## Why

The training images are close-up photographs of distress filling the frame. Our
frames are wide dashcam views where the carriageway is a small, oblique band near
the bottom, often behind a windscreen, at 2048 px downscaled into a 192 px patch.
A hairline crack that occupies 200 pixels in a training image occupies three in
ours. No amount of classifier tuning recovers information the resize destroyed.

## What it changes in precision@25

Nothing measurable, and not because the model is weak but because the imagery is
thin: the 240 labelled frames sit on 9 of the 1,999 segments. A pavement signal
covering 9 segments cannot move a top-25 metric, and feeding a near-random label
into those 9 would only add noise. I am not reporting a precision@25 delta for
this because the experiment cannot produce a meaningful one.

## Verdict

Keep the current in-domain classifier, which is trained on the same kind of frame. Its
0.879 accuracy / 0.758 balanced in the table above is **in-sample** - those are the frames it
learned from - so the honest figure for it is the sequence-grouped cross-validation in
`reports/realdata_report.md`: 0.774 accuracy / 0.689 balanced on held-out frames. Still far
ahead of the Egyptian dataset's 0.182 / 0.473 here, which is the comparison that matters.
The Egyptian RDD dataset is not a shortcut to segment-level condition: it is a
distress-detection dataset, not a road-condition survey, and the domain gap
between its close-ups and dashcam frames is the whole problem.

What would actually help, in order: more hand-labelled Mapillary frames (cheap,
and every 100 frames improves the in-domain model); a real detector trained with
PyTorch on both RDD and our frames together; EGY_PDD's 14,612 annotated images if
access is ever granted, which are closer to survey conditions than RDD.
