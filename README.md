# QuantaTale

**KNOW MORE. SEE DIFFERENTLY.**

QuantaTale is a free, open-source, cloud-first production engine for narrated documentaries about Uganda, the pearl of Africa. Each documentary runs about five minutes and tells one story: how something happened, how Uganda changed over the years, what Uganda achieved, or what might have been if a different choice had been made. The narrative is the strength; the evidence rules keep it honest.

See [docs/uganda-documentaries.md](docs/uganda-documentaries.md) for the episode kinds, the slate of 21 planned episodes, source rules and commands.

## Principles

- **Zero-cost core:** no paid APIs, subscriptions, credits or stock footage are mandatory.
- **Cloud-only:** everything runs in GitHub and GitHub Actions; nothing needs installing locally.
- **Evidence before publication:** every factual sentence traces to a cited passage; important claims need two independent publishers; "what if" sentences are labelled and rest on cited facts.
- **Visuals:** code-made cartoon scenes plus AI-generated realistic images for every beat, always labelled. No real photographs are used.
- **Human approval where it matters:** counterfactual episodes and anything touching politics, conflict, ethnicity, religion or violence need the owner's approval.
- **Honest limits:** free runners have time, memory and storage limits; QuantaTale reports them rather than promising unlimited production.

## Commands

```
quantatale documentary-slate                  # validate the slate and list review gates
quantatale documentary-pictures SCRIPT           # draw the AI pictures a script asks for
quantatale documentary-check script.json      # is a researched script ready to render?
```

Research tools used while writing scripts: `discover`, `research-candidates`, `scholarly-discover`, `scholarly-retrieve`, `evidence-dossier`, `evidence-compare`.

## Layout

- `documentaries/slate.json`: the episode plans
- `data/source_registry.json`: who may be cited and which archives may supply images
- `src/factflow/`: the Python package (`factflow` is the import name; the CLI is `quantatale`)
- `.github/workflows/`: CI, documentary research, Buffer publication verification
