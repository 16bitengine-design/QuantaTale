# Script stage (pipeline stage 6): the ladder

The script stage turns a researched topic into a **ladder script**, the story shape shared by all reference videos (see `reference-videos.md`). It is deterministic and free; it makes no model call and never judges truth. Evidence rules are unchanged: a human still approves every script before publication.

## Length

**There is no length rule.** No minimum or maximum for words, rungs, scenes or seconds. One rung is a short video, thirty is a documentary. The renderer only checks that the narration is not empty and that the encoded video matches the narration's duration. The automated topic writer (`author-topics`) likewise no longer has a word window or scene count; its sentence-length, grounding and originality gates remain.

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

`--spec-out FILE` writes a **spec skeleton**: the narration, sources, claims and one caption beat per phrase of at most five words (`split_phrases` breaks at commas and natural pauses and keeps every word, so captions always cover the narration). Beats carry roles (`hook`, `problem`, `solution`, `payoff`, `cta`), claim ids, and `tag` hints taken from "That's the ..." for the label-tag stage. Objects, camera moves and overlays come from the visual-planning stage; until then the skeleton is deliberately not a valid storyboard.

`tests/fixtures/ladder_demo.json` is a layout fixture with no factual content; it is not publishable.

## Next

Visual planning from a skeleton (objects, camera, worlds), then label tags and number chips for the `tag` and `claims` hints.
