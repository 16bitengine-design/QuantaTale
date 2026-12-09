# Making a video about any topic

The pipeline accepts a plain question in the reference direction (how a thing, a machine, a structure or a body part works).
Nothing has to be hand-built first.

```
quantatale ladder-previews --topic "How does a refrigerator work?" --count 1
```

or run the **ladder previews** workflow with the `topic` input. Without a topic the workflow uses the verified seed pages as before.

## What happens

1. **Source discovery** (`topic_discovery.py`). Wikipedia's search and reference lists give *leads* only; Wikipedia is never quoted.
   Leads are kept when they belong to a registered publisher (`data/source_registry.json`, 40+ vetted publishers) or to an
   institutional domain (`.edu`, `.gov`, `.ac.uk`, ...), each registrable domain counting as its own independence group.
   Pages are fetched, scored for how many of the topic's words they use, and kept only if at least two independent groups remain.
   Run `discover-sources` (or the **discover sources** workflow) to see this stage alone; it needs no language model.
2. **Model (code only, never skipped).** Language models write words: titles, descriptions and scripts. Every picture is drawn by code and
   sound is Kokoro. A hand-built model in `workshop_models.py` is used when the question uses its `best_for` words. Otherwise the writer
   only *names* the parts it will show (`visuals.parts`: id and a short label, no shapes or colours) and `procedural_model.py` builds the
   model on the spot: shape from the part's name (coil, pipe, pump, valve ...), colour, and a deterministic layout in the order the story
   shows the parts. The built model is saved as `model.json` beside the preview. A script is never discarded for lack of a model.
3. **Script, gates and render** are unchanged: 110-180 s, hook/rungs/names/comparisons/callback/CTA, quote grounding and entailment,
   and the measured-length check after rendering.

## Limits (honest)

* A topic fails, with its reason in the report, when fewer than two independent publishers can be found, when the free language models are
  out of quota, or when the writer cannot satisfy the gates.
* A model built on the spot is plainer than a hand-built one (generic shapes in a zigzag). Hand-built models stay the best quality; the catalog can grow topic by topic.
* Dangerous subjects (weapons, drugs): mechanism only, no doses, recipes or instructions; the editorial reviewer must check them.
* Everything remains a preview: publishing stays off and human editorial approval is required.

## Real behaviour (physics)

A model can name a `physics` entry in `factflow/physics.py`. Its numbers, not hand-picked colours, then drive what the
picture shows. The refrigerator uses an R-134a vapour-compression cycle: flow colour is the fluid temperature at each end of
a part, dot speed follows gas or liquid, and tests check saturation pressures against published tables and the first law
(heat out = heat in + work). Each physics entry lists its sources and simplifications; it is never presented as
engineering-grade. Topics without a physics entry still render, with their flows marked as illustrative.

## Standing quality rules (every topic, every video)

These were settled while building the refrigerator and now apply to every model, hand-built or generated:

1. **Whole machine in view.** `plan_visuals` sets `framing: {whole: true}` for every topic: a camera fitted to the whole
   machine, framed below the caption area. Nothing pops in; narration only chooses which part the camera pushes toward.
2. **Action first.** Every part is present and every pipe is flowing from the first frame. The opening starts tight on the
   action and pulls back to reveal the machine (`REVEAL_SECONDS`).
3. **Never a held picture.** The camera drifts and pushes in every few seconds; `check_motion` fails any stretch over 2 s
   in which nothing visibly changes, and the writer's gates include it.
4. **Real behaviour.** A model may name a `physics` entry (temperatures, speeds, cooling) and `ambient` effects (heat
   rising, cold air sinking) so what moves is what really moves.
5. **Real proportions, no exaggeration.** Thin pipes, true-to-life layout, small dots; never oversized shapes that lose meaning.
6. **Think like a marketer.** A scroll-stopping first sentence built from a true, surprising everyday action, short concrete
   sentences, a small surprise in each fix, a payoff that twists the hook and an open closing question. Curiosity comes from
   true facts, never exaggeration.

## Words and pictures match (cues, highlight, backdrop)

- **Cues.** A model may list `cues`: `{id, match, effect}`. While a sentence matching the regex is spoken, the effect runs
  (heat leaking in, gas squeezed, a burst at the valve, bubbles forming, heat moving into the coil, the loop repeating).
  What the narration says happens is what the picture shows. Models without cues still get the highlight below.
- **Highlight.** A soft glow marks the part currently being explained.
- **Backdrop.** A model may give a `backdrop` (`top`, `bottom`, and `left`/`right` glow colours) so the background means
  something (the fridge: warm light behind the hot side, cool behind the cold side) instead of a flat grey.
- **Parts that work.** A part may carry `anim` (for example the compressor squeezing) so it visibly works while it runs.

## Look and coverage (applies to every topic)

Reference videos (a car engine, a river bridge, a cargo ship, an eyelid twitch, solar panels in a blackout) share one recipe, and so does every QuantaTale video:

- **A real place, never a void.** Each topic stands in a world chosen for it (`workshop_worlds.py`): kitchen, workshop, valley, harbour, street, rooftop, tissue close-up, or the bright open `stage` (sky, checker floor, hills, clouds) that generated topics use by default. The `kitchen` world is built at real size (1 unit = 10 cm) with a checker floor, tiled wall, window, shelf, lamp and plant.
- **Recognisable things, not boxes.** Anything people know (food, a person, a tree, a toy car, a mug) is a `prop` with a `kind` from `PROP_KINDS` (`apple`, `milk`, `bottle`, `jar`, `cheese`, `eggs`, `mug`, `person`, `tree`, `toycar`), built from a few low-poly pieces in `workshop_scene.html`. A prop's main body takes the object's colour so warming, cooling and highlights still show on it. Use a prop for every everyday comparison ("like a bicycle tyre") instead of an abstract shape.
- **The camera cuts.** In whole-machine view every beat is split into shots of about `SHOT_SECONDS` (3.2 s) from `SHOT_CYCLE`: wide, close on the part being explained, low detail, high angle. Each shot also creeps in slightly, so the picture is never frozen. The first seconds start tight on the action and pull back; housings are always shown whole. A close shot is never nearer than the part itself fits in frame (captions keep the top of the frame clear).
- **Polish.** Every frame gets a soft vignette (`VIGNETTE_STRENGTH`) so the eye goes to the middle; outlines are faint so surfaces read as low-poly, not as line drawings.
