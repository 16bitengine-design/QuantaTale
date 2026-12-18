"""AI pictures for every beat. No photographs are used anywhere.

A beat lists what it needs in ``visual.pictures`` (``ai_prompt`` + ``depicts``). Pictures are generated
with an open-source model on the runner (or a free hosted service) into a content-addressed folder, so
a re-run only draws what changed and runners can split the work with ``--shard i/n``. The renderer then
reads the folder through :func:`build_manifest`; a picture that is missing is reported and that beat
falls back to its icon scene.
"""
from __future__ import annotations

import hashlib
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

USER_AGENT = "QuantaTale/0.1 (https://github.com/16bitengine-design/QuantaTale)"
LOCAL_MODEL = "stable-diffusion-v1-5/stable-diffusion-v1-5"  # Stable Diffusion 1.5; CreativeML OpenRAIL-M licence
FALLBACK_MODEL = "SG161222/Realistic_Vision_V5.1_noVAE"  # used only if the first cannot load (needs the VAE below)
VAE_MODEL = "stabilityai/sd-vae-ft-mse"
STEPS = 20
SIZE = (512, 384)

# Everything is drawn as a realistic image set in Uganda. The negative prompt keeps out the wrong country
# (skyscrapers, desert, Gulf-style architecture), cartoons and text.
# House style: a painted 1990s children's-encyclopedia illustration. It reads as art, so small errors in
# local detail are far less jarring than in a fake photograph. Uganda comes right after the subject, and the
# text encoder reads only 77 tokens, so these stay short.
UGANDA = "Uganda, East Africa, red earth, banana groves, papyrus, green hills"
STYLE = "vintage 1990s encyclopedia illustration, gouache painting, flat bold colours, visible brush texture"
PLACE_SUFFIX = f", {UGANDA}, {STYLE}, no people"
OBJECT_SUFFIX = f", {STYLE}, plain background"
FIGURE_SUFFIX = f", {UGANDA}, {STYLE}, historical scene, figures seen from behind"
NEGATIVE = ("photograph, photo, 3d render, text, letters, watermark, logo, skyscraper, tall glass buildings, desert, sand dunes, "
            "Dubai, Gulf city, mosque, minaret, Arabic architecture, snow, pine trees, low quality, blurry, deformed, distorted face")
FIGURE_SUBJECTS = {"historical_scene", "character_illustration"}
LABELS = {"historical_scene": "AI RECONSTRUCTION"}
DEFAULT_LABEL = "AI ILLUSTRATION"

Generator = Callable[..., bytes]


class Blocked(ValueError):
    """The model's safety checker refused the image."""


_pipeline: Any = None


def local_generator(prompt: str, suffix: str = PLACE_SUFFIX, seed: int = 0) -> bytes:
    """Open-source model on the runner's CPU: no outside service. Needs the ``images`` extra."""
    global _pipeline
    import io

    if _pipeline is None:
        from diffusers import DPMSolverMultistepScheduler, StableDiffusionPipeline  # lazy: heavy optional dependency

        from diffusers import AutoencoderKL

        try:
            _pipeline = StableDiffusionPipeline.from_pretrained(LOCAL_MODEL)  # safety checker stays on
        except (OSError, ValueError) as exc:
            print(f"model {LOCAL_MODEL} could not load ({exc}); using {FALLBACK_MODEL}", flush=True)
            _pipeline = StableDiffusionPipeline.from_pretrained(FALLBACK_MODEL, vae=AutoencoderKL.from_pretrained(VAE_MODEL))
        _pipeline.scheduler = DPMSolverMultistepScheduler.from_config(
            _pipeline.scheduler.config, algorithm_type="dpmsolver++", solver_order=2, use_karras_sigmas=True, final_sigmas_type="sigma_min")
        _pipeline.set_progress_bar_config(disable=True)
    import torch

    result = _pipeline(prompt + suffix, negative_prompt=NEGATIVE, guidance_scale=6.0, num_inference_steps=STEPS, width=SIZE[0], height=SIZE[1],
                       generator=torch.Generator("cpu").manual_seed(seed))
    if any(getattr(result, "nsfw_content_detected", None) or []):
        raise Blocked("safety checker blocked the image")
    buffer = io.BytesIO()
    result.images[0].save(buffer, "PNG")
    return buffer.getvalue()


def hosted_generator(prompt: str, suffix: str = PLACE_SUFFIX, seed: int = 0) -> bytes:
    """Free key-less web service (Pollinations): no guarantees; use only if the local model is unavailable."""
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt + suffix)
           + f"?width={SIZE[0]}&height={SIZE[1]}&nologo=true&seed={seed}&negative=" + urllib.parse.quote(NEGATIVE))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as response:  # noqa: S310
        return response.read()


def get_generator(engine: str) -> Generator:
    if engine == "local":
        return local_generator
    if engine == "hosted":
        return hosted_generator
    raise ValueError(f"unknown image engine {engine!r}; use 'local' or 'hosted'")


def jobs(script: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for ci, chapter in enumerate(script.get("chapters", [])):
        for bi, beat in enumerate(chapter.get("beats", [])):
            for k, pic in enumerate((beat.get("visual") or {}).get("pictures") or []):
                depicts = pic.get("depicts", "generic_scene")
                suffix = FIGURE_SUFFIX if depicts in FIGURE_SUBJECTS else OBJECT_SUFFIX if depicts == "generic_object" else PLACE_SUFFIX
                digest = hashlib.sha1(f"{LOCAL_MODEL}|{STEPS}|{pic['ai_prompt']}|{suffix}".encode()).hexdigest()[:16]
                out.append({"key": f"{ci}:{bi}", "k": k, "prompt": pic["ai_prompt"], "depicts": depicts, "suffix": suffix,
                            "file": f"{digest}.png", "label": LABELS.get(depicts, DEFAULT_LABEL)})
    return out


def generate(script: dict[str, Any], dest: str | Path, generator: Generator, shard: tuple[int, int] = (0, 1)) -> dict[str, Any]:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    index, total = shard
    report: dict[str, Any] = {"made": 0, "reused": 0, "failed": [], "skipped": []}
    for job in jobs(script):
        if int(job["file"][:8], 16) % total != index:
            continue
        path = dest / job["file"]
        if path.exists() and path.stat().st_size > 0:
            report["reused"] += 1
            continue
        for seed in range(3):  # a different seed if the safety checker objects
            try:
                path.write_bytes(generator(job["prompt"], suffix=job["suffix"], seed=seed))
                report["made"] += 1
                print(f"made {job['key']}#{job['k']} {job['file']}", flush=True)
                break
            except Blocked:
                continue
            except (OSError, ValueError, RuntimeError, ImportError) as exc:
                report["failed"].append(f"{job['key']}#{job['k']}: {exc}")
                break
        else:
            report["skipped"].append(f"{job['key']}#{job['k']}: blocked by the safety checker")
    return report


def build_manifest(script: dict[str, Any], dest: str | Path) -> dict[str, Any]:
    """``{"ci:bi": [{path, label, prompt, depicts}, ...]}`` for pictures that exist, plus ``_missing``."""
    dest = Path(dest)
    manifest: dict[str, Any] = {}
    missing: list[str] = []
    for job in jobs(script):
        path = dest / job["file"]
        if path.exists() and path.stat().st_size > 0:
            manifest.setdefault(job["key"], []).append({"path": str(path), "label": job["label"], "prompt": job["prompt"], "depicts": job["depicts"]})
        else:
            missing.append(f"{job['key']}#{job['k']} {job['prompt'][:60]!r}")
    manifest["_missing"] = missing
    return manifest
