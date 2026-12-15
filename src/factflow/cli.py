"""Command-line interface for QuantaTale."""
from __future__ import annotations

import argparse
import re
import json
import sys
from pathlib import Path

from factflow.discovery import discover_candidates, load_feed_config
from factflow.evidence_dossier import build_evidence_dossier
from factflow.evidence_comparison import compare_evidence
from factflow.fact_research import research_discovery_candidates
from factflow.research import build_research_report, load_source_registry
from factflow.scholarly_discovery import discover_scholarly_metadata
from factflow.scholarly_fulltext import retrieve_open_access_passages
from factflow.topic import TopicValidationError, load_topic
from factflow.topic_library import add_discovery_report, load_library, save_library, library_summary, register_production_spec
from factflow.video_render import render_sample_video


def split_urls(values: list[str]) -> list[str]:
    """``--source-url`` values may each hold several addresses separated by spaces or commas (one workflow input, several pages)."""
    return [u for v in values for u in re.split(r"[\s,]+", v) if u.startswith("https://")]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quantatale", description="QuantaTale production tools.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="Validate a topic JSON file.")
    validate_parser.add_argument("topic_file", help="Path to the topic JSON file.")

    research_parser = subparsers.add_parser(
        "research-report", help="Assess registered evidence for each topic claim."
    )
    research_parser.add_argument("topic_file", help="Path to the topic JSON file.")
    research_parser.add_argument("--registry", default=None, help="Optional publisher registry JSON.")
    research_parser.add_argument("--check-links", action="store_true", help="Check source URL reachability.")
    research_parser.add_argument("--output", default=None, help="Optional path for the JSON report.")

    discover_parser = subparsers.add_parser(
        "discover", help="Collect candidate story leads from curated public RSS/Atom feeds."
    )
    discover_parser.add_argument("--feeds", default=None, help="Optional discovery feed configuration.")
    discover_parser.add_argument("--registry", default=None, help="Optional publisher registry JSON.")
    discover_parser.add_argument("--limit", type=int, default=30, help="Maximum candidate leads (1-200).")
    discover_parser.add_argument("--output", default="build/discovery-candidates.json", help="JSON output path.")

    candidates_parser = subparsers.add_parser(
        "research-candidates", help="Fetch discovered articles and extract unreviewed claim candidates."
    )
    candidates_parser.add_argument("discovery_report", help="Stage 3 discovery-candidates JSON file.")
    candidates_parser.add_argument("--registry", default=None, help="Optional publisher registry JSON.")
    candidates_parser.add_argument("--limit", type=int, default=10, help="Maximum article pages to retrieve (1-50).")
    candidates_parser.add_argument("--max-candidates-per-source", type=int, default=12)
    candidates_parser.add_argument("--output", default="build/research-candidates.json", help="JSON output path.")

    dossier_parser = subparsers.add_parser(
        "evidence-dossier", help="Discover related feed evidence and flag possible differences for review."
    )
    dossier_parser.add_argument("research_report", help="Stage 4A research-candidates JSON file.")
    dossier_parser.add_argument("--feeds", default=None, help="Optional discovery feed configuration.")
    dossier_parser.add_argument("--registry", default=None, help="Optional publisher registry JSON.")
    dossier_parser.add_argument("--feed-limit", type=int, default=100, help="Maximum feed leads to inspect (1-200).")
    dossier_parser.add_argument("--article-limit", type=int, default=20, help="Maximum related pages to retrieve (1-50).")
    dossier_parser.add_argument("--output", default="build/evidence-dossiers.json", help="JSON output path.")
    scholarly_parser = subparsers.add_parser(
        "scholarly-discover", help="Find unreviewed scholarly metadata leads via free Crossref and Europe PMC APIs."
    )
    scholarly_parser.add_argument("research_report", help="Stage 4A research-candidates JSON file.")
    scholarly_parser.add_argument("--claim-limit", type=int, default=20, help="Maximum claim candidates to search (1-50).")
    scholarly_parser.add_argument("--results-per-provider", type=int, default=5, help="Results per API and claim (1-10).")
    scholarly_parser.add_argument("--output", default="build/scholarly-leads.json", help="JSON output path.")

    comparison_parser = subparsers.add_parser(
        "evidence-compare", help="Compare collected passages with claim candidates and produce human-review signals."
    )
    comparison_parser.add_argument("research_report", help="Stage 4A research-candidates JSON file.")
    comparison_parser.add_argument("--scholarly", default=None, help="Optional Stage 4B-3 scholarly-passages JSON file.")
    comparison_parser.add_argument("--dossiers", default=None, help="Optional Stage 4B feed evidence-dossiers JSON file.")
    comparison_parser.add_argument("--passage-limit-per-claim", type=int, default=100, help="Maximum passages compared per claim (1-250).")
    comparison_parser.add_argument("--output", default="build/evidence-comparisons.json", help="JSON output path.")

    fulltext_parser = subparsers.add_parser(
        "scholarly-retrieve", help="Retrieve bounded full-text passages from explicitly open-access Europe PMC records."
    )
    fulltext_parser.add_argument("scholarly_report", help="Stage 4B-2 scholarly-leads JSON file.")
    fulltext_parser.add_argument("--article-limit", type=int, default=20, help="Maximum OA articles to retrieve (1-50).")
    fulltext_parser.add_argument("--passages-per-article", type=int, default=40, help="Maximum passages per article (1-40).")
    fulltext_parser.add_argument("--output", default="build/scholarly-passages.json", help="JSON output path.")
    library_parser = subparsers.add_parser(
        "library-add-discovery", help="Persist discovered story leads without approving them for production."
    )
    library_parser.add_argument("discovery_report", help="Discovery-candidates JSON report.")
    library_parser.add_argument("--library", default="production/topic-library.json", help="Persistent topic library JSON.")

    register_parser = subparsers.add_parser(
        "library-register-spec", help="Register a production spec; only explicitly approved specs become selectable."
    )
    register_parser.add_argument("spec_file", help="Reviewed production specification JSON.")
    register_parser.add_argument("--library", default="production/topic-library.json", help="Persistent topic library JSON.")

    author_parser = subparsers.add_parser(
        "author-topics", help="Automatically write and gate new topics with the free LLM provider chain.")
    author_parser.add_argument("--count", type=int, default=3, help="Maximum topics to accept this run.")
    author_parser.add_argument("--library", default="production/topic-library.json", help="Persistent topic library JSON.")
    author_parser.add_argument("--specs-dir", default="production/specs", help="Directory for new specs.")
    author_parser.add_argument("--registry", default=None, help="Optional publisher registry JSON.")
    author_parser.add_argument("--seeds", default="production/source-seeds.json", help="Verified source pages the writer may use.")
    author_parser.add_argument("--output", default="build/topic-authoring.json", help="JSON report path.")

    ingest_parser = subparsers.add_parser(
        "ingest-drafts", help="Gate assistant-written topic drafts and add the accepted ones to the library.")
    ingest_parser.add_argument("--drafts-dir", default="production/drafts", help="Directory of draft JSON files.")
    ingest_parser.add_argument("--library", default="production/topic-library.json")
    ingest_parser.add_argument("--specs-dir", default="production/specs")
    ingest_parser.add_argument("--registry", default=None)
    ingest_parser.add_argument("--ledger", default="production/publishing-ledger.json",
                               help="Publishing ledger; topics listed there are locked and cannot be rewritten.")
    ingest_parser.add_argument("--output", default="build/draft-ingest.json")

    seeds_probe = subparsers.add_parser("probe-seeds", help="Fetch candidate source pages and report which yield usable text.")
    seeds_probe.add_argument("--candidates", default="production/seed-candidates.json")
    seeds_probe.add_argument("--output", default="build/seed-probe.json")
    seeds_probe.add_argument("--registry", default=None)
    seeds_probe.add_argument("--min-paragraphs", type=int, default=3)
    seeds_probe.add_argument("--min-chars", type=int, default=800)
    probe_parser = subparsers.add_parser("source-text", help="Print the paragraphs the evidence gates would see for page URLs.")
    probe_parser.add_argument("urls", nargs="+")
    probe_parser.add_argument("--registry", default=None)
    probe_parser.add_argument("--max-paragraphs", type=int, default=16)

    motif_parser = subparsers.add_parser("motif-report", help="Count 3D vs flat animations and list flat ones still used by topics.")
    motif_parser.add_argument("--specs-dir", default="production/specs")

    number_parser = subparsers.add_parser("number-report", help="List narration sentences that state a number without comparing situations.")
    number_parser.add_argument("--specs-dir", default="production/specs")

    language_parser = subparsers.add_parser("language-report", help="List narration sentences that are hard for a general audience.")
    language_parser.add_argument("--specs-dir", default="production/specs")

    script_parser = subparsers.add_parser(
        "script-check", help="Check a ladder script (hook, But/So rungs, sourced figures); optionally write a caption-beat skeleton.")
    script_parser.add_argument("script_file", help="Ladder script JSON (see docs/script-stage.md).")
    script_parser.add_argument("--spec-out", default=None, help="Write a spec skeleton (narration, sources, caption beats) here.")

    plan_parser = subparsers.add_parser(
        "visual-plan", help="Turn a ladder script with a 'visuals' block into a complete spec (world, objects, camera, tags).")
    plan_parser.add_argument("script_file", help="Ladder script JSON with a 'visuals' block (see docs/script-stage.md).")
    plan_parser.add_argument("--spec-out", required=True, help="Write the planned spec here.")

    write_parser = subparsers.add_parser(
        "script-write", help="Have the language-model chain draft a ladder script from fetched source passages, gate it, and plan its visuals.")
    write_parser.add_argument("--question", required=True, help="The topic question the video answers.")
    write_parser.add_argument("--sources-file", required=True,
                              help="JSON list of fetched pages: [{publisher, title, url, paragraphs: [...]}].")
    write_parser.add_argument("--script-out", required=True, help="Write the accepted ladder script here.")
    write_parser.add_argument("--spec-out", required=True, help="Write the planned spec (preview) here.")

    previews_parser = subparsers.add_parser(
        "ladder-previews", help="Author many gated preview topics (ladder script + planned spec each); never publishes or registers them.")
    previews_parser.add_argument("--count", type=int, default=3, help="Maximum topics to accept this run.")
    previews_parser.add_argument("--previews-dir", default="production/previews", help="Where each topic's script.json and spec.json go.")
    previews_parser.add_argument("--library", default="production/topic-library.json", help="Topic library, read only to avoid repeating titles.")
    previews_parser.add_argument("--registry", default=None, help="Optional publisher registry JSON.")
    previews_parser.add_argument("--seeds", default="production/source-seeds.json", help="Verified source pages the writer may use.")
    previews_parser.add_argument("--output", default="build/ladder-previews.json", help="JSON report path.")
    previews_parser.add_argument("--topic", action="append", default=[], help="Make a preview for this question (any topic; repeatable). Sources are discovered and a model is chosen or designed; seeds are not used.")
    previews_parser.add_argument("--source-url", action="append", default=[], help="A page you trust for the requested topic (repeatable). It must belong to a registered publisher.")
    previews_parser.add_argument("--queue", default=None, help="JSON file with a list of topic questions to make (same as repeated --topic).")
    previews_parser.add_argument("--seen-file", default=None, help="JSON list of titles from earlier runs (read, then extended with this run's accepted titles) so topics are not repeated across runs.")

    discover_parser = subparsers.add_parser(
        "discover-sources", help="Find registered-publisher pages for a topic question (no language model, no key needed) and report what was found.")
    discover_parser.add_argument("--topic", required=True, help="The topic question, e.g. How does a refrigerator work?")
    discover_parser.add_argument("--source-url", action="append", default=[], help="A page you trust for this topic (repeatable).")
    discover_parser.add_argument("--show-text", action="store_true", help="Print every kept page's paragraphs (so a script can quote them exactly).")
    discover_parser.add_argument("--output", default="build/discovered-sources.json", help="JSON report path.")

    render_previews_parser = subparsers.add_parser(
        "render-previews", help="Render every preview topic's spec to a narrated vertical video (preview samples only).")
    render_previews_parser.add_argument("--previews-dir", default="production/previews", help="Folder of per-topic previews.")
    render_previews_parser.add_argument("--output-dir", default="build/preview-videos", help="Where each topic's video goes.")
    render_previews_parser.add_argument("--output", default="build/render-previews.json", help="JSON report path.")

    seg_parser = subparsers.add_parser(
        "render-segmented", help="Render a long workshop video in independent segments: prepare, segment N, join.")
    seg_parser.add_argument("step", choices=["prepare", "segment", "join"], help="prepare: narration + plan; segment: one segment; join: assemble.")
    seg_parser.add_argument("spec_file", help="Workshop spec JSON.")
    seg_parser.add_argument("--output-dir", required=True, help="Working and output folder shared by all three steps.")
    seg_parser.add_argument("--segment-seconds", type=float, default=60.0, help="Target segment length for 'prepare' (at least 2).")
    seg_parser.add_argument("--index", type=int, default=None, help="Segment number for 'segment'.")

    stock_parser = subparsers.add_parser("topic-stock", help="Report never-used publishable topics.")
    stock_parser.add_argument("--library", default="production/topic-library.json")
    stock_parser.add_argument("--ledger", default="production/publishing-ledger.json")
    stock_parser.add_argument("--minimum", type=int, default=4)
    stock_parser.add_argument("--output", default="build/topic-stock.json")

    interest_parser = subparsers.add_parser(
        "score-library", help="Score every production spec for public interest and store the result.")
    interest_parser.add_argument("--library", default="production/topic-library.json")

    status_parser = subparsers.add_parser(
        "library-status", help="Report approved topic reserve health without approving candidates."
    )
    status_parser.add_argument("--library", default="production/topic-library.json", help="Persistent topic library JSON.")
    status_parser.add_argument("--minimum-ready", type=int, default=14, help="Target approved-ready topic reserve.")
    status_parser.add_argument("--output", default="build/topic-library-status.json", help="JSON status report path.")

    render_parser = subparsers.add_parser(
        "render-sample", help="Render a sourced sample short using free procedural graphics, TTS and FFmpeg."
    )
    render_parser.add_argument("spec_file", help="Sample video specification JSON.")
    render_parser.add_argument("--output-dir", default="build/sample-video", help="Directory for MP4 and sidecar files.")

    slate_parser = subparsers.add_parser("documentary-slate", help="Validate the Uganda documentary slate and list episodes.")
    slate_parser.add_argument("--slate", default="documentaries/slate.json")

    script_check = subparsers.add_parser("documentary-check", help="Check a researched documentary script and report publication readiness.")
    script_check.add_argument("script_file", help="Documentary script JSON.")

    images_parser = subparsers.add_parser("documentary-images", help="Find openly licensed archive images for slate episodes (leads for human review).")
    images_parser.add_argument("--episode", action="append", default=[], help="Episode id; repeat for several. Default: all.")
    images_parser.add_argument("--slate", default="documentaries/slate.json")
    images_parser.add_argument("--output", default="build/documentary-images.json")

    return parser


def _documentary_command(args) -> int:
    from factflow import documentary, documentary_images

    if args.command == "documentary-slate":
        slate = documentary.load_slate(args.slate)
        errors = documentary.validate_slate(slate)
        for plan in slate.get("episodes", []):
            gate = "owner approval" if plan.get("approval_required") else "automatic gates"
            print(f"{plan['id']:40} {plan['kind']:14} {plan['status']:10} {gate}")
        for error in errors:
            print(f"SLATE ERROR: {error}", file=sys.stderr)
        return 1 if errors else 0

    if args.command == "documentary-check":
        try:
            script = json.loads(Path(args.script_file).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"DOCUMENTARY ERROR: {exc}", file=sys.stderr)
            return 1
        result = documentary.readiness(script)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["ready"] else 1

    slate = documentary.load_slate(args.slate)
    wanted = set(args.episode)
    plans = [p for p in slate.get("episodes", []) if not wanted or p["id"] in wanted]
    if wanted and len(plans) != len(wanted):
        print("DOCUMENTARY ERROR: unknown episode id", file=sys.stderr)
        return 1
    report = {p["id"]: documentary_images.find_images(p.get("image_queries", [])) for p in plans}
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Image leads for {len(plans)} episodes written to {args.output}")
    return 0


def _load_seen(path: str | None) -> set[str]:
    if not path:
        return set()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(t) for t in data} if isinstance(data, list) else set()


def _save_seen(path: str | None, seen: set[str], accepted: list[dict]) -> None:
    if not path:
        return
    titles = seen | {str(a.get("title", "")) for a in accepted if a.get("title")}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(sorted(titles), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    args = build_parser().parse_args()

    if args.command.startswith("documentary-"):
        return _documentary_command(args)

    if args.command == "library-register-spec":
        try:
            spec = json.loads(Path(args.spec_file).read_text(encoding="utf-8"))
            library = load_library(args.library)
            added = register_production_spec(library, args.spec_file, spec)
            save_library(library, args.library)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"TOPIC LIBRARY ERROR: {exc}", file=sys.stderr)
            return 1
        print(("Registered" if added else "Updated") + f" production spec: {args.spec_file}")
        print("Selection status: " + ("approved_ready" if spec.get("editorial_approved") is True else "awaiting_editorial_review"))
        return 0

    if args.command == "library-add-discovery":
        try:
            report = json.loads(Path(args.discovery_report).read_text(encoding="utf-8"))
            library = load_library(args.library)
            result = add_discovery_report(library, report)
            save_library(library, args.library)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"TOPIC LIBRARY ERROR: {exc}", file=sys.stderr)
            return 1
        summary = library_summary(library)
        print(f"Added {result['added']} leads; skipped {result['duplicates']} duplicates.")
        print(f"Library totals: {summary}")
        print("All discovered leads remain unreviewed and blocked from production.")
        return 0

    if args.command == "motif-report":
        import json as _json
        from collections import Counter
        from factflow.visual_motifs import HOLOGRAPHIC_3D, MOTIFS
        used: Counter[str] = Counter()
        for path in sorted(Path(args.specs_dir).glob("*.json")):
            spec = _json.loads(path.read_text(encoding="utf-8"))
            for scene in spec.get("scenes", []):
                used[str(scene.get("motif", "none"))] += 1
        flat_used = {name: n for name, n in used.items() if name not in HOLOGRAPHIC_3D}
        print(f"Motifs: {len(HOLOGRAPHIC_3D)} holographic 3D of {len(MOTIFS)} total")
        print(f"Scenes in topics: {sum(used.values())}; still flat: {sum(flat_used.values())}")
        for name, n in sorted(flat_used.items(), key=lambda kv: -kv[1]):
            print(f"  flat: {name} x{n}")
        return 0

    if args.command == "number-report":
        import json as _json
        from factflow.topic_authoring import lone_number_sentences
        total = 0
        for path in sorted(Path(args.specs_dir).glob("*.json")):
            spec = _json.loads(path.read_text(encoding="utf-8"))
            for sentence in lone_number_sentences(str(spec.get("narration", ""))):
                total += 1
                print(f"  {path.stem}: {sentence[:110]}")
        print(f"Sentences stating a lone number: {total}")
        return 0

    if args.command == "script-check":
        from factflow.script_ladder import check_script, skeleton_spec
        try:
            script = json.loads(Path(args.script_file).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"SCRIPT ERROR: {exc}", file=sys.stderr)
            return 1
        result = check_script(script)
        for warning in result["warnings"]:
            print(f"warning: {warning}")
        for error in result["errors"]:
            print(f"ERROR: {error}", file=sys.stderr)
        if result["errors"]:
            print(f"Script is not ready: {len(result['errors'])} error(s).", file=sys.stderr)
            return 1
        if args.spec_out:
            skeleton = skeleton_spec(script)
            Path(args.spec_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.spec_out).write_text(json.dumps(skeleton, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Wrote spec skeleton with {len(skeleton['beats'])} caption beats: {args.spec_out}")
        print("Script is valid. Facts still need human editorial review before publication.")
        return 0

    if args.command == "render-previews":
        from factflow.ladder_batch import render_previews
        report = render_previews(Path(args.previews_dir), Path(args.output_dir))
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for item in report["rendered"]:
            print(f"  rendered {item['topic']}: {item['duration_seconds']} s")
        for item in report["failed"]:
            print(f"  FAILED {item['topic']}: {item['error']}", file=sys.stderr)
        print(f"Rendered {len(report['rendered'])}, failed {len(report['failed'])}. Preview samples only; nothing is published.")
        return 1 if report["failed"] else 0

    if args.command == "discover-sources":
        from factflow.topic_discovery import discover_sources
        found = discover_sources(args.topic, load_source_registry(), extra_urls=split_urls(args.source_url))
        if args.show_text:
            for page in found["sources"]:
                print(f"=== SOURCE {page['url']} ({page['publisher']}, group {page['group']})")
                for i, para in enumerate(page["paragraphs"]):
                    print(f"[{i}] {para}")
        found["sources"] = [{k: v for k, v in s.items() if k != "paragraphs"} | {"paragraph_count": len(s["paragraphs"])} for s in found["sources"]]
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{len(found['sources'])} pages in {len(found['groups'])} independent groups: {', '.join(found['groups']) or 'none'}")
        for note in found["notes"]:
            print(f"  {note}")
        return 0 if len(found["groups"]) >= 2 else 1

    if args.command == "ladder-previews":
        from factflow.ladder_batch import author_previews, author_requested
        from factflow.llm_providers import ProviderChain
        from factflow.topic_authoring import load_seeds
        try:
            library = load_library(args.library)
            registry = load_source_registry(args.registry) if args.registry else load_source_registry()
            chain = ProviderChain()
            existing = {str(i.get("title", "")).replace("| QuantaTale", "").strip() for i in library.get("production_specs", [])}
            seen = _load_seen(args.seen_file)
            requested = [t.strip() for t in args.topic if t.strip()]
            if args.queue:
                queued = json.loads(Path(args.queue).read_text(encoding="utf-8"))
                requested += [str(q if isinstance(q, str) else q.get("question", "")).strip() for q in queued]
            if requested:
                report = author_requested(chain, registry, Path(args.previews_dir), requested[:args.count] if args.count else requested, extra_urls=split_urls(args.source_url))
            else:
                report = author_previews(chain, registry, Path(args.previews_dir), count=args.count, seeds=load_seeds(args.seeds),
                                         existing_titles=existing | seen)
            report["provider_failures"] = chain.failures[:40]
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"LADDER PREVIEWS ERROR: {exc}", file=sys.stderr)
            return 1
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _save_seen(args.seen_file, seen, report["accepted"])
        print(f"Accepted {len(report['accepted'])}, rejected {len(report['rejected'])}; providers used: {report['provider_usage']}")
        for item in report["rejected"]:
            print(f"  rejected: {item['question'][:70]} -> {item['reason'][:900]}")
        for failure in report.get("provider_failures", [])[:12]:
            print(f"  provider failure: {str(failure)[:300]}")
        if report.get("note"):
            print(f"  note: {report['note']}")
        if report.get("error"):
            print(f"LADDER PREVIEWS ERROR: {report['error']}", file=sys.stderr)
            if not report["accepted"]:
                return 1
            print(f"  stopped early with {len(report['accepted'])} of {args.count} accepted; the accepted previews are kept and rendered.")
        print("Previews only: nothing registered or published; gates are not complete fact verification.")
        return 0

    if args.command == "script-write":
        from factflow.ladder_writer import write_ladder
        from factflow.llm_providers import ProviderChain
        try:
            sources = json.loads(Path(args.sources_file).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"SOURCES ERROR: {exc}", file=sys.stderr)
            return 1
        if not isinstance(sources, list) or len(sources) < 2:
            print("SOURCES ERROR: give at least two pages from independent publishers.", file=sys.stderr)
            return 1
        result = write_ladder(ProviderChain(), args.question, sources)
        if not result["accepted"]:
            for problem in result["problems"]:
                print(f"REJECTED: {problem}", file=sys.stderr)
            print(f"Script not accepted after {result['attempts']} attempt(s); nothing written.", file=sys.stderr)
            return 1
        for path, data in ((args.script_out, result["script"]), (args.spec_out, result["spec"])):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Accepted after {result['attempts']} attempt(s): {args.script_out}, {args.spec_out}")
        print("Preview only: automated gates are not complete fact verification.")
        return 0

    if args.command == "visual-plan":
        from factflow.visual_plan import plan_visuals
        try:
            script = json.loads(Path(args.script_file).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"SCRIPT ERROR: {exc}", file=sys.stderr)
            return 1
        spec, problems = plan_visuals(script)
        if problems:
            for problem in problems:
                print(f"ERROR: {problem}", file=sys.stderr)
            print(f"Visual plan is not ready: {len(problems)} problem(s).", file=sys.stderr)
            return 1
        Path(args.spec_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.spec_out).write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Planned {len(spec['beats'])} beats in the '{spec['world']}' world: {args.spec_out}")
        print("Preview only: claims are unreviewed candidates until their sources are checked.")
        return 0

    if args.command == "language-report":
        import json as _json
        from factflow.topic_authoring import hard_to_follow, split_sentences
        total, rewrite = 0, []
        for path in sorted(Path(args.specs_dir).glob("*.json")):
            spec = _json.loads(path.read_text(encoding="utf-8"))
            narration = str(spec.get("narration", ""))
            notes = hard_to_follow(narration)
            if not (split_sentences(narration) or [""])[0].endswith("?"):
                notes.append("does not open with a friendly question")
            for note in notes:
                total += 1
                print(f"  {path.stem}: {note}")
            if notes:
                rewrite.append(path.stem)
        print(f"Sentences hard for a general audience: {total}")
        print(f"Topics to rewrite for a friendlier, slower pace: {len(rewrite)}")
        return 0

    if args.command == "probe-seeds":
        from factflow.topic_authoring import fetch_passages
        registry = load_source_registry(args.registry) if args.registry else load_source_registry()
        urls = json.loads(Path(args.candidates).read_text(encoding="utf-8"))["urls"]
        results = []
        for url in urls:
            why: list[str] = []
            page = fetch_passages(url, registry, why=why)
            if page is None:
                results.append({"url": url, "ok": False, "why": " | ".join(why)[:200]})
                print(f"FAIL {url}: {results[-1]['why']}")
                continue
            chars = sum(len(p) for p in page["paragraphs"])
            usable = len(page["paragraphs"]) >= args.min_paragraphs and chars >= args.min_chars
            results.append({"url": url, "ok": usable, "group": page["group"], "paragraphs": len(page["paragraphs"]), "chars": chars})
            print(f"{'OK  ' if usable else 'THIN'} {url} group={page['group']} paragraphs={len(page['paragraphs'])} chars={chars}")
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
        print(f"{sum(r['ok'] for r in results)} of {len(results)} pages usable")
        return 0

    if args.command == "source-text":
        from factflow.topic_authoring import fetch_passages
        registry = load_source_registry(args.registry) if args.registry else load_source_registry()
        for url in args.urls:
            why: list[str] = []
            page = fetch_passages(url, registry, why=why)
            if page is None:
                print(f"=== FAILED {url}: {' | '.join(why)}")
                continue
            print(f"=== OK {url} (publisher {page['publisher']}, group {page['group']})")
            for number, paragraph in enumerate(page["paragraphs"][:args.max_paragraphs]):
                print(f"[{number}] {paragraph[:700]}")
        return 0

    if args.command == "ingest-drafts":
        from factflow.llm_providers import ProviderChain
        from factflow.topic_authoring import ingest_drafts
        try:
            library = load_library(args.library)
            registry = load_source_registry(args.registry) if args.registry else load_source_registry()
            chain = ProviderChain()
            ledger_path = Path(args.ledger)
            ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {}
            locked = {str(v.get("spec")) for v in ledger.values() if isinstance(v, dict) and v.get("spec")}
            report = ingest_drafts(chain, library, registry, Path(args.specs_dir), Path(args.drafts_dir), locked_specs=locked)
            report["provider_failures"] = chain.failures[:40]
            if report["accepted"]:
                save_library(library, args.library)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"DRAFT INGEST ERROR: {exc}", file=sys.stderr)
            return 1
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for failure in report["provider_failures"]:
            print(f"  provider skipped: {failure}")
        for item in report["rejected"] + report["deferred"]:
            print(f"  not accepted: { {k: v for k, v in item.items() if k != 'source_text'} }")
            for url, paragraphs in item.get("source_text", {}).items():
                for number, paragraph in enumerate(paragraphs):
                    print(f"    page text {url} [{number}]: {paragraph}")
        print(f"Ingested {len(report['accepted'])}, rejected {len(report['rejected'])}, deferred {len(report['deferred'])}")
        return 0

    if args.command == "author-topics":
        from factflow.llm_providers import ProviderChain
        from factflow.topic_authoring import author_topics, load_seeds
        try:
            library = load_library(args.library)
            registry = load_source_registry(args.registry) if args.registry else load_source_registry()
            chain = ProviderChain()
            report = author_topics(chain, library, registry, Path(args.specs_dir), count=args.count, seeds=load_seeds(args.seeds))
            report["provider_failures"] = chain.failures[:40]
            if report["accepted"]:
                save_library(library, args.library)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"TOPIC AUTHORING ERROR: {exc}", file=sys.stderr)
            return 1
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for failure in report.get("provider_failures", []):
            print(f"  provider skipped: {failure}")
        print(f"Accepted {len(report['accepted'])}, rejected {len(report['rejected'])}; providers used: {report['provider_usage']}")
        for item in report["rejected"]:
            print(f"  rejected: {item['question'][:70]} -> {item['reason'][:900]}")
        if report.get("note"):
            print(f"  note: {report['note']}")
        if report.get("error"):
            print(f"TOPIC AUTHORING ERROR: {report['error']}", file=sys.stderr)
            return 1
        return 0

    if args.command == "score-library":
        from factflow.topic_interest import score_spec
        library = load_library(args.library)
        scored = 0
        for item in library["production_specs"]:
            try:
                spec = json.loads(Path(item["spec_path"]).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, KeyError):
                print(f"  could not read {item.get('spec_path')}; left unscored")
                continue
            result = score_spec(spec)
            item["interest_score"], item["interest_reasons"] = result["score"], result["reasons"]
            scored += 1
        save_library(library, args.library)
        print(f"Scored {scored} of {len(library['production_specs'])} specs.")
        return 0

    if args.command == "topic-stock":
        from factflow.publishing_slots import unused_topic_count
        library = load_library(args.library)
        ledger_path = Path(args.ledger)
        ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {}
        unused = unused_topic_count(library, ledger)
        result = {"unused_publishable_topics": unused, "minimum": args.minimum, "low": unused < args.minimum}
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"Unused publishable topics: {unused} (minimum {args.minimum})")
        return 0

    if args.command == "library-status":
        if args.minimum_ready < 1:
            print("TOPIC LIBRARY STATUS ERROR: minimum-ready must be at least 1.", file=sys.stderr)
            return 1
        try:
            library = load_library(args.library)
            summary = library_summary(library)
            report = {
                "schema_version": 1,
                "minimum_ready_target": args.minimum_ready,
                "approved_ready": summary["approved_ready"],
                "eligible_for_publishing": summary["eligible_for_publishing"],
                "blocked_by_evidence": summary["blocked_by_evidence"],
                "needs_replenishment": summary["eligible_for_publishing"] < args.minimum_ready,
                "summary": summary,
                "publication_gate": "only_explicitly_human_approved_specs_are_selectable",
            }
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"TOPIC LIBRARY STATUS ERROR: {exc}", file=sys.stderr)
            return 1
        print(f"Editorially approved topics: {summary['approved_ready']}")
        print(f"Eligible for publishing: {summary['eligible_for_publishing']} / target {args.minimum_ready}")
        print(f"Blocked by evidence checks: {summary['blocked_by_evidence']}")
        print(f"Unreviewed candidates: {summary['unreviewed_leads']}")
        print(f"Status report: {output_path}")
        if report["needs_replenishment"]:
            print("WARNING: approved topic reserve is below target; editorial review and approval are required.")
        return 0

    if args.command == "render-segmented":
        from factflow import segmented_render as seg
        try:
            if args.step == "prepare":
                plan = seg.prepare(args.spec_file, args.output_dir, args.segment_seconds)
                print(f"Prepared {len(plan['segments'])} segment(s), {plan['frame_count']} frames at {plan['fps']} fps "
                      f"({plan['duration']:.1f} s).")
            elif args.step == "segment":
                if args.index is None:
                    print("SEGMENT RENDER ERROR: --index is required for the 'segment' step.", file=sys.stderr)
                    return 1
                done = seg.render_segment(args.spec_file, args.output_dir, args.index)
                print(f"Rendered segment {done['segment']}: {done['frames']} frames.")
            else:
                done = seg.join(args.spec_file, args.output_dir)
                print("SEGMENTED VIDEO JOINED AND QUALITY-CHECKED")
                print(f"Video: {done['video']}")
                print(f"Duration: {done['duration_seconds']} seconds in {done['segments']} segment(s), {done['frames']} frames at {done['fps']} fps")
                print("Preview sample only; not approved for publication.")
        except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
            print(f"SEGMENTED RENDER ERROR: {exc}", file=sys.stderr)
            return 1
        return 0

    if args.command == "render-sample":
        try:
            result = render_sample_video(args.spec_file, args.output_dir)
        except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
            print(f"SAMPLE RENDER ERROR: {exc}", file=sys.stderr)
            return 1
        print("SAMPLE VIDEO RENDERED AND QUALITY-CHECKED")
        print(f"Video: {result['video']}")
        print(f"Duration: {result['duration_seconds']} seconds")
        print(f"Format: {result['width']}x{result['height']} at {result['fps']} fps")
        print(f"File size: {result['size_bytes']} bytes")
        print(f"Metadata: {result['metadata']}")
        return 0

    if args.command == "evidence-compare":
        if not 1 <= args.passage_limit_per_claim <= 250:
            print("EVIDENCE COMPARISON ERROR: passage limit must be between 1 and 250.", file=sys.stderr)
            return 1
        try:
            research = json.loads(Path(args.research_report).read_text(encoding="utf-8"))
            scholarly = json.loads(Path(args.scholarly).read_text(encoding="utf-8")) if args.scholarly else {}
            dossiers = json.loads(Path(args.dossiers).read_text(encoding="utf-8")) if args.dossiers else {}
            report = compare_evidence(
                research, scholarly, dossiers,
                passage_limit_per_claim=args.passage_limit_per_claim,
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"EVIDENCE COMPARISON ERROR: {exc}", file=sys.stderr)
            return 1
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Compared passages for {report['candidate_count']} claim candidates; all signals remain unreviewed.")
        print(f"Evidence comparison report: {output_path}")
        return 0

    if args.command == "scholarly-retrieve":
        if not 1 <= args.article_limit <= 50 or not 1 <= args.passages_per_article <= 40:
            print("SCHOLARLY RETRIEVAL ERROR: limits out of range.", file=sys.stderr)
            return 1
        try:
            scholarly = json.loads(Path(args.scholarly_report).read_text(encoding="utf-8"))
            report = retrieve_open_access_passages(
                scholarly, article_limit=args.article_limit,
                passages_per_article=args.passages_per_article,
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"SCHOLARLY RETRIEVAL ERROR: {exc}", file=sys.stderr)
            return 1
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Retrieved {report['passage_count']} unreviewed passages from {report['retrieved_article_count']} open-access articles.")
        print(f"Scholarly passage report: {output_path}")
        return 0

    if args.command == "scholarly-discover":
        if not 1 <= args.claim_limit <= 50 or not 1 <= args.results_per_provider <= 10:
            print("SCHOLARLY DISCOVERY ERROR: limits out of range.", file=sys.stderr)
            return 1
        try:
            research = json.loads(Path(args.research_report).read_text(encoding="utf-8"))
            report = discover_scholarly_metadata(research, claim_limit=args.claim_limit,
                                                 results_per_provider=args.results_per_provider)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"SCHOLARLY DISCOVERY ERROR: {exc}", file=sys.stderr)
            return 1
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Collected {report['lead_count']} unreviewed scholarly metadata leads.")
        print(f"Scholarly discovery report: {output_path}")
        return 0

    if args.command == "evidence-dossier":
        if not 1 <= args.feed_limit <= 200 or not 1 <= args.article_limit <= 50:
            print("DOSSIER ERROR: feed-limit must be 1-200 and article-limit must be 1-50.", file=sys.stderr)
            return 1
        try:
            research = json.loads(Path(args.research_report).read_text(encoding="utf-8"))
            registry = load_source_registry(args.registry) if args.registry else load_source_registry()
            feeds = load_feed_config(args.feeds) if args.feeds else load_feed_config()
            report = build_evidence_dossier(
                research, registry, feeds,
                feed_limit=args.feed_limit, article_limit=args.article_limit,
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"DOSSIER ERROR: {exc}", file=sys.stderr)
            return 1
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        discovery = report["discovery"]
        print(
            f"Built {report['dossier_count']} evidence dossiers; "
            f"retrieved {discovery['retrieved_article_count']} related articles."
        )
        print(f"Evidence dossier report: {output_path}")
        return 0

    if args.command == "research-candidates":
        if not 1 <= args.limit <= 50:
            print("RESEARCH ERROR: --limit must be between 1 and 50.", file=sys.stderr)
            return 1
        try:
            discovery = json.loads(Path(args.discovery_report).read_text(encoding="utf-8"))
            registry = load_source_registry(args.registry) if args.registry else load_source_registry()
            report = research_discovery_candidates(
                discovery, registry, limit=args.limit,
                max_candidates_per_source=args.max_candidates_per_source,
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"RESEARCH ERROR: {exc}", file=sys.stderr)
            return 1
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Extracted {report['claim_candidate_count']} unreviewed claim candidates from {report['source_count']} sources.")
        print(f"Research candidate report: {output_path}")
        return 0
    if args.command == "discover":
        if not 1 <= args.limit <= 200:
            print("DISCOVERY ERROR: --limit must be between 1 and 200.", file=sys.stderr)
            return 1
        try:
            config = load_feed_config(args.feeds) if args.feeds else load_feed_config()
            registry = load_source_registry(args.registry) if args.registry else load_source_registry()
            report = discover_candidates(config, registry, limit=args.limit)
        except ValueError as exc:
            print(f"DISCOVERY ERROR: {exc}", file=sys.stderr)
            return 1
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Discovered {report['candidate_count']} candidate leads; report: {output_path}")
        for result in report["feed_results"]:
            print(f"- {result['publisher_id']}: {result['status']}")
        return 0

    try:
        topic = load_topic(args.topic_file)
    except TopicValidationError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1

    if args.command == "validate":
        print(f"VALID: {topic['title']} ({topic['id']})")
        print(f"Claims: {len(topic['claims'])} | Scenes: {len(topic['scenes'])}")
        return 0

    try:
        registry = load_source_registry(args.registry) if args.registry else load_source_registry()
    except ValueError as exc:
        print(f"RESEARCH ERROR: {exc}", file=sys.stderr)
        return 1

    report = build_research_report(topic, registry, check_links=args.check_links)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
        print(f"Research report written to {output_path}")
    else:
        print(rendered)

    if any(item["status"] == "unsupported_or_unregistered" for item in report["claim_statuses"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
