# Script stage (pipeline stage 6): the ladder

The script stage turns a researched topic into a **ladder script**, the story shape shared by all reference videos (see `reference-videos.md`). It is deterministic and free; it makes no model call and never judges truth. Evidence rules are unchanged: a human still approves every script before publication.

## Length

**Length: every automatically written video must run 110 to 180 seconds** (owner rule, 2026-12-05). The script stage itself still accepts any hand-written ladder, but `script-write` and `ladder-previews` apply `ladder_structure.py`: the narration is estimated with the renderer's own pacing (words at 0.9x speed plus the sentence pauses) and must land at least 6 s inside the window, and after rendering the measured duration is checked again; a video outside 110-180 s is reported as failed, never as rendered. The writer drafts in three parts (opening, middle, ending) so a 300 to 380 word script fits a free-model reply.

## Format

```json
{
  "title": "...",
  "sensitive": false,
  "claims": {"c1": {"text": "A cable holds 27,572 wires.", "source": "https://..."}},
  "hook": "If you drop a log across a river, you've got a bridge.",
  "rungs": [
    {"problem": "But make it longer, and it snaps in the middle.",
     "fix": "So you stand a post in the river.",
     "name": "That's the pier.",
     "more": [{"say": "Each cable holds 27,572 wires.", "claims": ["c1"]}]}
  ],
  "payoff": ["..."], "callback": "...", "responsibility": "...", "cta": "..."
}
```

A sentence is a string or `{"say", "claims", "tag"}`. Spoken order: hook, each rung (problem, fix, name, more), payoff, callback, responsibility, call to action.

## Checks (`quantatale script-check FILE`)

Errors block the script:

- a title, a hook, at least one rung and a call to action;
- every problem has its fix; problems open with *But / Yet / Until / However*, fixes with *So*; a name sentence reads "That's the ...";
- one sentence per item, ending in `. ? !`;
- **any sentence that states a figure (digits, "thousand", "percent", ...) cites a claim, and every claim has an https source**;
- a script marked `sensitive` (health or safety) has a `responsibility` sentence that points to a doctor or other professional help.

Warnings advise: no callback, a hook that is neither a question nor addressed to "you", repeated sentences, unused claims, and the shared plain-language rules (sentences over 18 words, very long words, jargon).

## Output

`--spec-out FILE` writes a **spec skeleton**: the narration, sources, claims and one caption beat per phrase of at most five words (`split_phrases` breaks at commas and natural pauses and keeps every word, so captions always cover the narration). Beats carry roles (`hook`, `problem`, `solution`, `payoff`, `cta`), claim ids, and `tag` hints taken from "That's the ..." for the label-tag stage. Objects, camera moves and overlays come from the visual-planning stage (below); until then the skeleton is deliberately not a valid storyboard.

`tests/fixtures/ladder_demo.json` is a layout fixture with no factual content; it is not publishable.

## Next

Number chips for the `claims` hints, and more worlds (rooftop/street, macro).

## Visual planning: `quantatale visual-plan`

`quantatale visual-plan script.json --spec-out spec.json` turns a script into a complete, valid workshop spec
(`src/factflow/visual_plan.py`). It is deterministic: the same script always gives the same spec.

Add a `visuals` block to the script and, per sentence, an optional `show` and `camera`:

```json
"visuals": {"world": "harbour",                       // optional: otherwise picked from the story's words
            "objects": {"wax": {"shape": "box", "pos": [6,0.5,-2], "size": [5.2,0.15,2.5], "color": "#e8c34a"}},
            "framing": {"frame_all": 0.7, "distance_scale": 1.0},      // optional
            "overlays": {"4": {"kind": "figure", "number": "12", "unit": "coins", "text": "12", "source": "https://..."}}},
"rungs": [{"problem": "...", "fix": {"say": "So you rub the paper with wax.", "show": {"id": "wax", "action": "add"}, "camera": "orbit"}}]
```

Rules: one world per video; the hook adds the first object unless it says otherwise; every "So" fix must `show` an
object being added or changed (the planner refuses a fix that changes nothing); the first beat of each sentence carries its
`show` and the rest hold, so captions never interrupt the scene; camera defaults to hold on problems, push in on fixes and
names, pull back on the payoff; tags come from "That's the X." Overlays are never invented: give one (with a source if it
shows a number) or leave it out. Everything the planner makes is a **preview**; claims stay unreviewed candidates until
their sources are checked.

## Automatic writer: `quantatale script-write`

`quantatale script-write --question "..." --sources-file pages.json --script-out script.json --spec-out spec.json` asks the
language-model chain (free providers, see `llm_providers.py`) to draft a ladder script **and** its `visuals` block from fetched
source passages (`src/factflow/ladder_writer.py`). It follows the reference-video method and then applies the same gates as every
other topic; nothing is written unless all pass:

1. `check_script` and `visual-plan` must succeed (every fix visibly adds or changes an object).
2. Every factual sentence is tied to a quote copied verbatim from a fetched page, and numbers must appear in that quote. The hook,
   callback, call to action and responsibility line are framing and need no quote.
3. A second model pass confirms each sentence is supported and reports conflicts.

The model gets one repair attempt with the failed checks fed back. At least two pages from independent publishers are required. The
result is a **preview** candidate: these gates are automated checks, not complete fact verification, and the spec says so.

## Many topics: `quantatale ladder-previews`

`quantatale ladder-previews --count N` proposes topics from the verified source seeds, fetches at least two independent pages for
each, and runs `script-write` on every one (`src/factflow/ladder_batch.py`). Each accepted topic gets its own folder,
`<previews-dir>/<title-slug>/script.json` and `spec.json`, so every topic has its own script in the reference style. Rejected
topics are listed with the reason. Topics that repeat an existing subject, or reuse source pages an earlier preview used, are
skipped.

Previews are **samples for judging quality**: they are not added to the topic library or the publishing ledger, and nothing is
published. The `QuantaTale ladder previews` workflow (manual) runs this in GitHub Actions and uploads the previews as an artifact
(kept 14 days). `quantatale render-previews` renders every preview to a narrated vertical video (the same renderer as the pilot); the workflow runs it after authoring and uploads the videos as the `quantatale-preview-videos` artifact. A failed render is reported and makes the run fail; it is never hidden. Planned specs carry `publishing_enabled: false`.
