# Uganda documentaries

QuantaTale now makes documentaries about Uganda, "the pearl of Africa". Each runs about five minutes (270-330 s of narration). The narrative is the strength; the evidence rules below keep it honest.

## Four kinds of episode

| Kind | What it tells | Review |
|---|---|---|
| `history` | How events unfolded, from the kingdoms to the present | Automatic gates; owner approval if tagged sensitive |
| `progress` | How a measurable thing changed over the years | Automatic gates |
| `achievement` | A person, place or effort Uganda can be proud of | Automatic gates |
| `counterfactual` | "What if X had been done instead of Y?" | Always owner approval |

Anything tagged `politics`, `conflict`, `ethnicity`, `religion`, `violence` or `contested` needs the owner's approval, whatever its kind. `publishing_enabled` stays `false` until a script passes `quantatale documentary-check`.

## Where the stories come from

1. **The slate** (`documentaries/slate.json`) lists 21 episodes as *research plans*: a logline, research questions, candidate sources. A plan asserts no facts.
2. **The source registry** (`data/source_registry.json`) lists who may be cited: Uganda Bureau of Statistics, Bank of Uganda, Parliament, Uganda Wildlife Authority, Makerere, World Bank, IMF, WHO, UNAIDS, UNESCO, FAO, Our World in Data, Library of Congress, UK National Archives, British Library, Britannica, Smithsonian, IUCN and peer-reviewed journals (DOI). Wikipedia is not citable; it may only suggest leads.
3. **Research** reuses the existing discovery, evidence-dossier and scholarly stages. A claim needs the exact supporting passage, its URL and retrieval date; an `important` claim needs two independent publishers.

## Where the visuals come from

- **Code-made:** animated maps, timelines, data charts and diagrams, drawn with the existing procedural renderer.
- **Archive images:** public-domain or open-licence photographs and maps, found with `quantatale documentary-images` (Wikimedia Commons metadata) or taken from the registry's archives. Each needs an accepted licence (public domain, CC0, CC BY, CC BY-SA, OGL), a credit shown on screen, and a human check that the picture shows what the narration says. Non-commercial and no-derivatives licences are refused.

## Script rules (enforced by `documentary-check`)

- Chapters made of beats of at most 32 words, each with its own visual (pacing).
- A `fact` beat cites claim ids, and every number in the narration must appear in the cited claims.
- A `transition` beat has no numbers or claims.
- A `speculation` beat (counterfactual episodes only) names `basis_claim_ids`, sounds like speculation ("could", "might", "if ...") and shows the on-screen label `WHAT IF`.
- First chapter id is `hook`: open on action, not background.

## Commands

```
quantatale documentary-slate                     # validate the slate, list episodes and review gates
quantatale documentary-images --episode nile-source   # find open-licence image leads
quantatale documentary-check build/script.json   # readiness report for a researched script
```

The manual workflow **QuantaTale documentary research** runs the image search for chosen episodes and attaches the result as a downloadable artifact.

## What was removed

The earlier science-explainer project (topic library, scripts, example videos, the sky/sunset/workshop renderers, the topic-authoring and publishing schedulers, and their workflows and docs) was deleted on 2026-12-15. It remains in the git history. Kept: the generic research and evidence tools, the Buffer posting code, and `production/publishing-ledger.json`, the record of what was already posted to Buffer.

## Not built yet

Researched scripts for each episode, the documentary renderer (16:9 chapters, map/timeline/chart scenes, credits), and the publishing schedule for finished documentaries. The rules, sources and plan above are what they build on.
