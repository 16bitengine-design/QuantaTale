# Cartoon explainer style

Every QuantaTale documentary is drawn in a fast 2D cartoon explainer style, entirely by code (`src/factflow/cartoon.py`, tokens in `data/visual_style.json`).

**Look**
- One recurring host: a character in a hoodie and headphones, bold black outlines, blocky two-tone cel shading, expressive poses (`idle`, `point`, `shrug`, `wave`, `think`) and a mouth that moves while narrating.
- Backgrounds: a flat room with a lightly blurred far wall (`room`), or moving diagonal stripes / a solid colour (`stripes`, `solid`) when icons carry the beat.
- Icons and UI mockups, black-outlined: calendar, speech bubble, browser window, badge, chart, map pin, book, clock, question mark, check. Other types (map, timeline, diagram) draw as labelled cards until dedicated art exists.
- Effects: comic `burst`, `crack`, `pixelate`, `glitch`.

**Motion**
- Whip-pan transitions with horizontal motion blur between beats (0.22 s).
- Snappy pop-in with overshoot for icons, host and text.
- Subjects centred, one idea per beat.

**Type**
- Big thick-outlined text, stacked and slightly angled, popping in one word at a time (max 4 words on screen, picked from the narration: numbers first, then longest words).

**Sober tone.** Episodes tagged `conflict`, `violence` or `politics` render in `sober` tone: loud effects (burst, crack, glitch) are switched off and the bounce is damped, so serious history is never played for laughs.

**Archival images** appear as credited cards with the licence credit shown on screen (`credit` in the scene).

## Use

```
quantatale documentary-render documentaries/style-demo.json --output build/demo.mp4        # 9:16
quantatale documentary-render script.json --format horizontal --output build/episode.mp4   # 16:9
```

Input is either a scene list (see `documentaries/style-demo.json`) or a researched documentary script; in a script a beat's `visual.scene` dict can override the defaults for that beat. The output is silent for now: Kokoro narration and exact word timing are the next stage (timing currently follows the 150 words-a-minute estimate). The manual workflow **QuantaTale cartoon style demo** renders the demo in GitHub Actions and attaches the MP4.
