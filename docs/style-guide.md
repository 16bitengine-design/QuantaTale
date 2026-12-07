# QuantaTale style guide (any topic)

The owner's subject-free guide. The pure look, visual grammar, pacing and delivery that every video follows.

## Visual aesthetic
- Clean low-poly / stylised 3D: slightly faceted geometry, soft bevels, smooth uncluttered surfaces; no photoreal grit.
- Matte/satin palette: calm, readable colours so parts separate without noise or neon glare.
- Cutaway and x-ray clarity: open walls, sliced housings or semi-transparent shells wherever hidden action matters.
- Minimal environment: sparse neutral setting, soft directional light, gentle contact shadows.

## Symbolic language
| Meaning | Symbol | Effect kind |
|---|---|---|
| Flow / transfer | coloured particles along a path | `flow`, `particles` |
| Energy / signal | glowing pulse along a line | `glow` |
| Intensity / state | colour shift or radial glow, numeric badge | `glow`, number chips |
| Friction / clash | brief spark burst | `burst` |
| Sound / vibration / impact | expanding concentric rings | `rings` |
| Travel / rotation | dashed directional arrow | `arrow` |
| Speed / output | simple gauge or meter | (planned) |

## Camera, pacing, editing
- Vertical 9:16, centred action, safe margins for text and social UI.
- Progressive build-up from one core element; cause-and-effect rhythm: each new piece solves the friction left by the previous beat.
- Motivated camera: pull back as the build grows, push in on key interactions, clean UI/device frame for the closing sign-off.
- Kinetic captions: large centred sans-serif, 2-5 word bursts timed to speech, key words highlighted.

## Voice
Brisk, conversational, plain-spoken; everyday comparisons and punchy summaries; crisp takeaway and a shareable sign-off.

## Checklist before any topic
1. A friction trigger for every addition.
2. Readable at phone scale: low-poly silhouettes, matte/satin contrast, cutaways over dense detail.
3. Lock the voice and the 2-5 word captions first; let the spoken rhythm drive push-ins, pull-backs and effects.

## Status in the code
Done: vertical framing, cutaway shells, flow particles, glow, spark bursts, rings, dashed arrows, kinetic captions (2-5 words),
motivated camera, neutral stage with soft light and shadows, calm blending (no neon). Planned: gauges, a closing UI/device frame,
bevelled low-poly parts. Opening (done): the finished machine runs for the hook, then falls back to its first part and is built up
part by part, each flow starting when its part is explained; `check_build_pace` flags long stretches with nothing new.
