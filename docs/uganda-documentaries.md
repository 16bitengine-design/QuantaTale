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
2. **The source registry** (`data/source_registry.json`) lists who may be cited: Uganda Bureau of Statistics, Bank of Uganda, Parliament, Uganda Wildlife Authority, Makerere, World Bank, IMF, WHO, UNAIDS, UNESCO, FAO, Our World in Data, Library of Congress, UK National Archives, British Library, Britannica, Smithsonian, IUCN, peer-reviewed journals (DOI), and primary texts: scanned historical books on the Internet Archive and Project Gutenberg (cited by book, author and year), local government and cultural institutions such as Jinja District Local Government and the Uganda Traditional Forum, and university repositories (Makerere, Nkumba, UNCST). A primary account such as Speke's journal is that author's own view, not independent confirmation; the script should say whose voice it is. Wikipedia is not citable; it may only suggest leads.
3. **Research** reuses the existing discovery, evidence-dossier and scholarly stages. A claim needs the exact supporting passage, its URL and retrieval date; an `important` claim needs two independent publishers.

## Where the visuals come from

Drawn by code in the fast 2D cartoon explainer style: a hoodie-and-headphones host, icons, UI mockups, whip-pan transitions and kinetic text. See [cartoon-style.md](cartoon-style.md). Public-domain or open-licence archive images (found with `quantatale documentary-images`) may appear as credited cards: accepted licences only (public domain, CC0, CC BY, CC BY-SA, OGL), credit shown on screen, and a human check that the picture shows what the narration says.

## Many voices (standing rule)

Every episode must let the people concerned speak, not just the record. Each plan lists its `stakeholders` (at least three: who, and why they matter), for example the kingdoms' cultural institutions, local communities and leaders, local councils, tourism bodies, researchers. Each claim in a script carries a `voice_type` (`local_community`, `local_leader`, `local_organisation`, `local_voice`, `government`, `institution`, `scholar`, `tourism`, `historical_account`, `news`). A script must let at least three kinds of voice speak, at least one of them local, and the narration says whose voice it is. Where a stakeholder has no citable statement yet, that gap is listed in the dossier's `still_needed` rather than filled in. Voices from tourism bodies and news are quoted only as what they say; a primary account (an explorer's journal) is that author's view.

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

Researched scripts for each episode, Kokoro narration with exact word timing, dedicated map and timeline art, and the publishing schedule for finished documentaries. The rules, sources and plan above are what they build on.

## Pictures

Each beat can ask for a picture with `visual.picture.query`. The render step fetches the best openly licensed Wikimedia Commons result and shows it as a credited card. If none exists, a beat may also carry `ai_prompt` and `depicts` (`landscape`, `water`, `generic_object` or `generic_scene`). The renderer then shows a cartoon-style AI illustration labelled **AI ILLUSTRATION**. AI images are never allowed for real people, real events or anything offered as evidence, and the validator rejects them. The default engine (`--image-engine local`) is the open-source `nota-ai/bk-sdm-small` Stable Diffusion model run on the GitHub runner's CPU (CreativeML OpenRAIL-M licence; its use restrictions apply). `--image-engine hosted` uses the free Pollinations web service instead, which has no guarantees. Every picture lands in `manifest.json` for human review.
