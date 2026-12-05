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
2. **Model.** If a catalog model fits the question (`best_for` words), it is used. Otherwise `model_design.py` asks the language model
   to design the parts from the passages, and only a design that passes geometric gates is accepted (6-14 parts, inside the frame,
   no stacked duplicates, at least 4 colours, valid tubes). Designed models are saved as `model.json` beside the preview.
3. **Script, gates and render** are unchanged: 110-180 s, hook/rungs/names/comparisons/callback/CTA, quote grounding and entailment,
   and the measured-length check after rendering.

## Limits (honest)

* A topic fails, with its reason in the report, when fewer than two independent publishers can be found, when the free language models are
  out of quota, or when the writer cannot satisfy the gates.
* A designed model is simpler than a hand-built one; hand-built catalog models stay the best quality and can be added per topic.
* Dangerous subjects (weapons, drugs): mechanism only, no doses, recipes or instructions; the editorial reviewer must check them.
* Everything remains a preview: publishing stays off and human editorial approval is required.
