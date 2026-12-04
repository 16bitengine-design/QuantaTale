# QuantaTale video direction (default for new videos)

> **Update:** four further references (bridge, cargo ship, solar panels, eyelid) now define the standing signature, per-topic worlds and script formula. See [`reference-videos.md`](reference-videos.md); where the two differ, that file wins.

Owner decision (2026-12-01): the style of the reference video "How a car engine works, from one drop of gasoline to 25 explosions per second" is the **default direction for all new QuantaTale videos**.

Reference measurements: 9:16, 720x1280, 30 fps, 3:00, about -21 LUFS, peak -2.9 dBFS. Only one real cut in 180 s (the outro); the rest is one continuous 3D camera take. About 55 narration pauses, so a new beat roughly every 3 s. The script outline below is read from on-screen captions; it is a style model, not a source for facts.

## 1. What the reference does

**Story shape: build it up from nothing**
1. Hook with a paradox.
2. Show the smallest possible mechanism.
3. Each "But..." in the narration names a problem, and the next object solves it. Viewers always know why the next part exists.
4. Payoff numbers, then an honest twist.
5. Soft call to action: a phone card with Follow, then Send.

**Visual language**
- One physical place the camera never leaves (the reference uses a workshop). Warm daylight, soft shadows, muted palette with a few strong accents.
- Chunky low-poly 3D with thin dark outlines. Cutaway cross-sections show the inside of things.
- The invisible is made visible: particles, glow and coloured flow lines.
- The camera follows the idea: dolly, orbit, push in, pull back.
- Overlays are small, purposeful and topic-dependent. The reference uses stroke chips, an RPM gauge and an air-fuel ratio because its subject is an engine; other topics will need different ones, or none. No paragraphs on screen.

**Captions**
- Top third of the frame, centred, large clean sans-serif, white with soft shadow, at most 3 lines.
- 2-8 words at a time, synced to the voice. One key word in bold; optionally a rounded selection box on the term to remember.
- The bottom of the frame stays free for the action.

## 2. Rules for every new storyboard

1. **One world, one take.** Objects persist across beats and are added or changed, never swapped out for a new composition.
2. **Every "But / So" adds or changes an object.** If a script beat has no visible change, rewrite the beat or the visual.
3. **Beats of about 2-4 seconds, with a phrase of at most five words.** Each beat maps one narration phrase to one object change, one camera move and, if useful, one overlay.
4. **Show the mechanism**, using cutaways, particles and flow lines, not labels on a static object.
5. **Every number on screen is sourced** in the evidence ledger. Overlays are optional, chosen per topic, and take the topic's accent colour (cyan only as a neutral fallback).
6. **Captions** follow the spec above (at most five words, top third) and stay inside the phone safe area.
7. **No other on-screen text.** No video title, channel watermark, tagline or production label. The only text in the frame is the caption, any optional topic overlay, and labels that are part of the explanation itself.
8. **End card** is a short follow-and-send phone card with configurable handle text.

## 3. Safety carve-out

Health, disease, disasters, war, nuclear, injury and similar topics, plus abstract topics and other worlds (Mars, the Moon and so on), keep the **holographic** profile, because a toy-like world would trivialise real harm or depict the subject wrongly. This matches `visual_style.choose_visual_style`; widening the workshop style to cover more topics means changing that function and its tests deliberately.

## 4. Roll-out status

Done:
1. Storyboard `beats` schema (`factflow.beats`).
2. Persistent workshop scene (`factflow.workshop` + `web/workshop_scene.html`): a warm low-poly workshop, objects added/changed/removed by beat and never swapped, one continuous eased camera that keeps the whole assembly in shot. It renders reproducibly in headless Chromium.

3. Effects (`factflow.workshop_effects`): particles (e.g. fuel-air mix), flow lines (a coloured path with moving dots) and glow with a light, switched on and off by beats with a short fade. Motion is a pure function of time, so renders are reproducible. The cut-open cylinder option from step 2 is the cutaway helper.

4. Overlay menu (`factflow.workshop_overlays`): numbered chip, gauge, ratio meter, value tag, counter and progress bar. **These are optional tools, not a standard set.** Use one only where the narration gives the viewer something to read off (a quantity, ratio, sequence of numbered steps or measurement); many topics need none. `check_overlays` allows overlays on at most a third of the beats, and the accent colour follows the topic (`spec["theme"]["accent"]`, else a per-overlay `color`, else the QuantaTale cyan as a neutral fallback). A beat shows its overlay for `hold` beats with a fade and a fill animation; overlays sit below the caption zone and leave the bottom of the frame free. Numbers need an https `source`; numbered chips are list markers and are exempt.

5. Caption v2 (`factflow.workshop_captions`): at most five words, centred in the top third, optional bold keyword and selection box in the topic accent; shrinks to fit two lines. The existing renderer (`video_render`) now also draws no title, watermark, tagline or "demo" label, and every profile uses captions of at most five words.

6. Connected to `video_render` as the `warm_workshop_low_poly_v1` profile (pilot). `validate_sample_spec` runs `check_workshop_spec`; `beat_spans` places each beat's phrase on the real per-sentence Kokoro timing; each frame is scene, optional overlays, caption, and nothing else. Captions must cover the narration word for word (`check_caption_coverage`) so the video works muted. If headless Chromium is missing the render fails with a clear error instead of substituting a different look. Schema additions the pilot needed: `hold` (caption-only beat), `globe` shape with a visible axis rod, `rot`, `orbit` (exact circle about a centre, so distance never changes), and an optional per-topic `framing`. The pilot is `examples/videos/earth-seasons-workshop.json` (same reviewed narration and sources as the low-poly seasons sample, `editorial_approved` stays false). `choose_visual_style` is unchanged, so a topic uses the profile only when its spec names it.

Planned, each as its own small PR:
7. Outro card template (optional; it is part of the video, not extra branding).
8. After human review of the pilot, switch the default for eligible topics in `choose_visual_style` (the safety carve-out above stays).

## Frame rate

The workshop profile renders at 30 fps, like the reference videos. Other profiles keep 24 fps. A spec may set its own whole-number
`"fps"` from 12 to 60 (a lower rate renders faster); anything else is refused before rendering starts. The rendered video's
metadata records the rate used.

## Long videos: segmented rendering

`quantatale render-segmented` renders a workshop video in independent segments so a long script never has to fit in one job:

1. `prepare SPEC --output-dir D --segment-seconds 60` makes the narration once and writes `plan.json` (exact frame ranges) and `captions.srt`.
2. `segment SPEC --output-dir D --index N` renders one segment's frames to `D/segments/seg-NNN.mp4`. A frame depends only on its time,
   so segments can run in any order or in parallel on different machines.
3. `join SPEC --output-dir D` checks every segment exists with exactly its planned frames, concatenates them, adds the narration and
   runs the same quality check as the single-job render, plus an exact frame-count check.

The manual `QuantaTale segmented render` workflow runs the three steps as `prepare` -> matrix of segment jobs -> `join` and uploads
the video. Segments are encoded without B-frames so joining never shifts timestamps. Workshop profile only.
