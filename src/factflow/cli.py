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
from factflow.research import load_source_registry
from factflow.scholarly_discovery import discover_scholarly_metadata
from factflow.scholarly_fulltext import retrieve_open_access_passages


def split_urls(values: list[str]) -> list[str]:
    """``--source-url`` values may each hold several addresses separated by spaces or commas (one workflow input, several pages)."""
    return [u for v in values for u in re.split(r"[\s,]+", v) if u.startswith("https://")]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quantatale", description="QuantaTale production tools.")
    subparsers = parser.add_subparsers(dest="command", required=True)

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
    slate_parser = subparsers.add_parser("documentary-slate", help="Validate the Uganda documentary slate and list episodes.")
    slate_parser.add_argument("--slate", default="documentaries/slate.json")

    script_check = subparsers.add_parser("documentary-check", help="Check a researched documentary script and report publication readiness.")
    script_check.add_argument("script_file", help="Documentary script JSON.")

    images_parser = subparsers.add_parser("documentary-images", help="Find openly licensed archive images for slate episodes (leads for human review).")
    images_parser.add_argument("--episode", action="append", default=[], help="Episode id; repeat for several. Default: all.")
    images_parser.add_argument("--slate", default="documentaries/slate.json")
    images_parser.add_argument("--output", default="build/documentary-images.json")

    probe_parser = subparsers.add_parser("documentary-pictures-probe", help="Show why Commons results were usable or not for each picture query in a script.")
    probe_parser.add_argument("script_file")

    preview_parser = subparsers.add_parser("documentary-render", help="Render a script or scene list in the 2D cartoon style (MP4, silent).")
    preview_parser.add_argument("input", help="Documentary script JSON, or a JSON file with a top-level 'scenes' list.")
    preview_parser.add_argument("--output", default="build/documentary.mp4")
    preview_parser.add_argument("--format", choices=["vertical", "horizontal"], default="vertical")
    preview_parser.add_argument("--narrate", action="store_true", help="Speak each beat with Kokoro and time scenes to the audio (needs the tts extra and espeak-ng).")
    preview_parser.add_argument("--fetch-pictures", action="store_true", help="Download an openly licensed Commons picture for each beat that asks for one (needs internet).")
    preview_parser.add_argument("--image-engine", choices=["local", "hosted"], default="local", help="AI illustration fallback: 'local' open model on this machine (default) or 'hosted' free web service.")
    preview_parser.add_argument("--pictures-dir", default="", help="Folder with a pictures manifest (default: next to the output).")
    preview_parser.add_argument("--max-seconds", type=float, default=0, help="Stop after this many seconds (0 = whole video).")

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

    if args.command == "documentary-pictures-probe":
        from factflow import documentary_images as di

        script = json.loads(Path(args.script_file).read_text(encoding="utf-8"))
        queries = sorted({((b.get("visual") or {}).get("picture") or {}).get("query") for ch in script["chapters"] for b in ch["beats"]} - {None})
        for q in queries:
            try:
                rows = di.diagnose(di.default_fetcher(di.search_url(q, 40)))
            except (OSError, ValueError) as exc:
                print(f"{q!r}: ERROR {exc}")
                continue
            print(f"{q!r}: {len(rows)} raw, {sum(r['usable'] == 'True' for r in rows)} usable")
            for r in rows[:6]:
                print(f"    {r['usable']:5} {r['mime']:12} [{r['licence_label']}] {r['title']}")
        return 0

    if args.command == "documentary-render":
        from factflow import cartoon

        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        pictures = {}
        if "scenes" not in data:
            from factflow import pictures as pics

            pdir = Path(args.pictures_dir or Path(args.output).parent / "pictures")
            if args.fetch_pictures:
                report = pics.fetch_pictures(data, pdir, generator=pics.get_generator(args.image_engine))
                print(f"Pictures: {len(report['pictures'])} fetched, {len(report['missing'])} without a usable picture")
                for line in report["missing"]:
                    print(f"PICTURE WARNING: {line}", file=sys.stderr)
            pictures = pics.load_manifest(pdir)
        scenes = data["scenes"] if "scenes" in data else cartoon.scenes_from_script(data, pictures)
        if args.max_seconds:
            kept, used = [], 0.0
            for scene in scenes:
                if used >= args.max_seconds:
                    break
                kept.append(scene)
                used += scene["seconds"]
            scenes = kept
        size = tuple(cartoon.STYLE["formats"][args.format])
        audio = None
        if args.narrate:
            from factflow import narration

            if "scenes" in data:
                print("DOCUMENTARY ERROR: --narrate needs a script, not a bare scene list", file=sys.stderr)
                return 1
            audio_dir = Path(args.output).parent / "narration"
            timeline = narration.synthesize(data, audio_dir)
            scenes = narration.apply_timeline(scenes, timeline)
            (audio_dir / "timeline.json").write_text(json.dumps(timeline, indent=1) + "\n", encoding="utf-8")
            audio = narration.concat_audio(timeline, audio_dir, audio_dir / "narration.wav")
        out = cartoon.render_video(scenes, args.output, size=size, fps=cartoon.STYLE["fps"], audio=audio)
        print(f"Rendered {len(scenes)} scenes to {out}")
        return 0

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


def main() -> int:
    args = build_parser().parse_args()

    if args.command.startswith("documentary-"):
        return _documentary_command(args)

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

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
