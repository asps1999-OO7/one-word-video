#!/usr/bin/env python3
"""Generate FLUX.2 spider-hero storyboard keyframes for the chase film."""
import argparse
import json
import time
from pathlib import Path

import torch
from diffusers import Flux2KleinPipeline

MODEL = "black-forest-labs/FLUX.2-klein-4B"
OUT = Path("temp/story")
OUT.mkdir(exist_ok=True)

HERO = (
    "a photorealistic man in a tight red-and-blue spandex superhero suit, "
    "bright red torso arms mask and boots, deep blue legs and chest sides, "
    "fine black web-line pattern across all the red sections, large white "
    "almond-shaped eye lenses with a black rim on the mask, face fully covered, "
    "athletic muscular build, cinematic movie hero"
)

STYLE = (
    "photorealistic, cinematic film still, 35mm, dramatic lighting, "
    "rich contrast, shallow depth of field, sharp focus, high detail, "
    "9:16 vertical composition"
)

NEG = "text, watermark, logo, deformed hands, extra fingers, extra limbs, blurry, low quality, cartoon, anime, illustration, painting"

SCENES = [
    ("01_esb_wide", "extreme wide establishing shot of the Manhattan skyline at dusk, a small photorealistic man in a red-and-blue spandex suit with black web pattern kneeling on the antenna spire of a tall skyscraper, giant moon, glowing city lights below, hazy orange-purple sky"),
    ("02_rooftop", "medium shot of a photorealistic man in a red-and-blue spandex suit with black web pattern sitting cross-legged on a rooftop ledge, leaning forward to look down at city traffic far below, large white almond lenses on the mask, warm rim light, city lights bokeh behind"),
    ("03_van_getaway", "street-level three-quarter shot of a white armored bank van at night, rear door open, two robbers in black ski masks carrying money bags, a distant small photorealistic red-and-blue spandex hero crouched on a rooftop in the background, cool street lighting, city canyons"),
    ("04_mask", "extreme close-up of a photorealistic man pulling a red-and-blue spandex mask over his head, black web pattern on the fabric, hands gripping the mask, one large white almond lens catching light, dramatic red and teal lighting, shallow depth of field"),
    ("05_leap", "side profile full-body shot of a photorealistic man in a red-and-blue spandex suit with black web pattern diving headfirst off a skyscraper ledge, arms stretched forward, web line shooting from his wrist, wind streaks, tower behind, dramatic night sky, motion blur"),
    ("06_swing_pov", "first-person POV swing through a night city, a red-gloved hand with black web pattern gripping a white web line in the bottom corner, skyscrapers rushing past with motion blur, dusk city glow"),
    ("07_swing_arc", "third-person full-body shot of a photorealistic man in a red-and-blue spandex suit with black web pattern swinging in a wide arc on a web line between skyscrapers, body stretched, iconic pose, night skyline behind, trailing motion blur, city lights below"),
    ("08_swing_low", "low-angle full-body shot of a photorealistic red-and-blue spandex hero swinging just above city traffic at night, police car with flashing lights below, cars with brake lights streaking, web line above, buildings towering, blue hour, motion blur"),
    ("09_van_roof", "a photorealistic man in a red-and-blue spandex suit with black web pattern crouched on the roof of a speeding white armored van on a wide avenue, one hand down, wind whipping the suit, street blurring past, dramatic low sunset light"),
    ("10_door_rip", "a photorealistic man in a red-and-blue spandex suit with black web pattern standing on the rear bumper of a speeding armored van ripping the back door off with both hands, door peeling back, metal bending, sparks flying, surprised robbers inside, motion blur on the road"),
    ("11_fight_inside", "tight interior shot of a photorealistic red-and-blue spandex hero brawling inside a van, blocking a punch from the shocked driver, cramped dynamic composition, dashboard lights glowing, dust in the air, cinematic dramatic lighting"),
    ("12_steer_site", "over-shoulder shot through a van windshield of a photorealistic red-and-blue hero yanking the steering wheel hard, a construction site with a huge pile of sand and gravel ahead through the glass, the driver recoiling, dust kicked up, dusk"),
    ("13_crash", "wide shot of an armored van crashing nose-first into a tall sand and gravel pile at a construction site, a massive sand dust explosion, a photorealistic red-and-blue spandex hero leaping clear in the foreground mid-air, debris flying, dramatic freeze-action"),
    ("14_landing", "a photorealistic man in a red-and-blue spandex suit with black web pattern crouched on a street lamp above a crashed van buried in sand, police cars with flashing lights around it, golden sunset light, medium shot, calm aftermath, city skyline in the far distance"),
]


def build_prompt(scene_desc: str) -> str:
    return f"{HERO}, {scene_desc}. {STYLE}"


def generate(pipeline, scene, height=1216, width=704, steps=5, seed=42):
    name, desc = scene
    prompt = build_prompt(desc)
    g = torch.Generator(device="cpu").manual_seed(seed + sum(ord(c) for c in name))
    t0 = time.time()
    img = pipeline(
        prompt=prompt,
        num_inference_steps=steps,
        height=height,
        width=width,
        max_sequence_length=256,
        generator=g,
    ).images[0]
    print(f"    {name}: {time.time() - t0:.0f}s")
    out = OUT / f"{name}.png"
    img.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None, help="generate only this scene name (for tests)")
    ap.add_argument("--steps", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    print("Loading FLUX.2-klein-4B...")
    t0 = time.time()
    pipe = Flux2KleinPipeline.from_pretrained(
        MODEL, torch_dtype=torch.float16
    )
    pipe.to("mps")
    print(f"  loaded in {time.time() - t0:.0f}s")

    scenes = SCENES
    if args.only:
        scenes = [s for s in SCENES if s[0] == args.only]
        if not scenes:
            raise SystemExit(f"no scene named {args.only}")

    manifest = {}
    for scene in scenes:
        name = scene[0]
        if (OUT / f"{name}.png").exists():
            print(f"    {name}: cached")
            continue
        generate(pipe, scene, steps=args.steps, seed=args.seed)
        manifest[name] = build_prompt(scene[1])
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
