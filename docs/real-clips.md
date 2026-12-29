# First real clips

Everything before this was built and measured on synthetic pose tracks. These are the
first real ones: seven phone clips of one right-handed batter in the nets, filmed by a
teammate and sent over WhatsApp. The videos stay on the batter's machine. They are not in
this repository and were never uploaded anywhere. Only the measurements below are recorded.

## What the clips were like

| | |
|---|---|
| Format | 478 × 850 **portrait**, H.264, labelled 30 fps, 3.6 to 9.6 s |
| Camera | hand-held, through the side netting, 5 to 15 m away |
| Batter height in frame | 0.19 to 0.34 of the frame (close clips), 0.03 to 0.07 (whole-lane shots) |
| Strokes | one per clip: three front-foot strokes (two clear drives), two others |

Server and browser pose extraction agreed closely: the median joint gap was 0.002 to 0.011
of the frame height. Once both used real timestamps (below), their frame counts agreed to
within 3 frames.

## What broke, and what changed

| Seen in the real clips | Effect | Change |
|---|---|---|
| The phone swung down to the kit bags mid-clip, and MediaPipe drew a small "batter" on them. Another clip tracked shoes near the lens. | Visibility looked fine, so the gate passed junk frames, and the stroke window and foot plant were measured over them. | `shotrecall_ml/segment.py` splits the track where the tracked body jumps more than a quarter of the frame or vanishes for 0.5 s. It drops pieces much smaller than the biggest body, then analyses only the piece with the most visible joints and a real swing. The filming advice says the tracking jumped and how much of the clip was used. |
| One clip claimed 30 fps but froze six times, up to 0.6 s at once: WhatsApp had dropped frames. | The server read it as 102 evenly spaced frames, so the swing looked 33% faster. | The server places frames by their real timestamps and resamples to an even 30 fps, as the browser already did by seeking. Both now measure frozen time, and over 0.25 s gets the advice "send the original". Both gave the same result on all seven clips (0.57 s for the frozen one). |
| The camera followed the ball after the shot. | Both ankles "moved" 1 to 3 torso lengths in the picture. Foot-plant detection, which compared where each foot started and ended in the whole clip, picked the recovery step after the shot. It said **back foot** on all five usable clips, but three were plainly front-foot strokes. | The stroke is now the 3 s stretch with the most hand movement, and the plant is looked for only before the hands' top speed (plus 0.1 s). Two drives now read **front foot**. The third, where the pan starts right at contact, now reports no plant instead of a wrong one. |
| Shoulder width / torso length was 0.40 to 0.60 on side-on clips. | The "not side-on" tip (over 0.55) fired on good clips. | Removed: this ratio can't tell side-on from end-on footage. |
| Every clip was portrait, and portrait worked. | The "film landscape" tip fired on every clip. | Removed. Turning the phone is now suggested only when the batter is cut off. |
| Usable close clips had the batter at 0.19 to 0.34 of the frame height. | The "too small" tip (under 0.30) fired on most of them. | The threshold is now 0.15. The two whole-lane clips (0.03 and 0.07) still get it, and still fail the gate. |
| In one close clip the front wrist was hidden behind the body and bat for half the frames. | The gate rejected it (needed 60% for each wrist). | Both hands hold one handle, so the gate now needs one wrist visible 60% of the time and the other 40%. |
| All seven clips were one session. | Search looks only in other sessions, so a new batter's first upload found nothing. | Until there is a second session, search ranks clips from the same session and says so. |

## Results after the changes

* **Gate:** 5 of 7 usable. The two whole-lane clips are rejected (ankles hidden in every
  frame), with "too small" advice.
* **Advice:** none on the three steady close clips. "Tracking jumped" on the kit-bag clip, and
  "dropped frames" on the frozen one.
* **Foot plant:** checked by eye on the three front-foot strokes. The side is now right where
  it was given, and the timing runs about 0.2 s (6 to 8 frames) late. Coaches can correct a
  plant by hand on the clip page.
* **Search (method B):** the three front-foot strokes ranked one another first. Method A
  (mean pose) barely separated anything on real clips (distances 0.02 to 0.11).
* **Synthetic benchmark:** unchanged, with byte-identical results. Synthetic foot plants went
  from 4 missed to 3, still 94% within 3 frames.

Seven clips from one batter are a smoke test, not an evaluation. The numbers that count
still come from the pilot (docs/pilot.md).

## Still open

* **Plant timing runs late on real footage.** On a hand-held camera, foot movement in the
  picture is mixed with camera movement. Measuring the feet against the background (the
  stumps, the crease) would fix this, but that needs background tracking the pipeline
  doesn't have yet.
* **The stroke window still includes bat-tapping before the stroke** (up to 3 s in all).
  DTW absorbs some of this. A cleaner downswing marker (for example, the hands reaching
  half their top speed) found the hit well on the real clips but lost the plant in many
  synthetic ones, so it wasn't adopted.
* Every real clip was one batter, one evening and one net. Left-handers, other nets,
  floodlights and other phones haven't been seen yet.
