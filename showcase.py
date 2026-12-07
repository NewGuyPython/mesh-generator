#!/usr/bin/env python3
"""Generate a suite of example landscapes showcasing all program features."""

import subprocess, sys, os
from pathlib import Path

EXAMPLES = [
    {
        "name": "01_flat_plane",
        "args": ["--size", "64", "--roughness", "0", "--mesh", "--export-obj"],
        "desc": "Flat walkable plane (roughness=0%)",
    },
    {
        "name": "02_gentle_hills",
        "args": ["--size", "64", "--roughness", "20", "--mesh", "--export-obj"],
        "desc": "Gentle rolling hills (roughness=20%)",
    },
    {
        "name": "03_biome_mountains",
        "args": ["--size", "64", "--roughness", "30",
                 "--mountain-level", "0.55", "--snow-level", "0.80",
                 "--moisture-scale", "1.3", "--season", "fall",
                 "--mesh", "--export-obj"],
        "desc": "Biome-adjusted mountains: lower tree line, more snow, lush valleys",
    },
    {
        "name": "04_crater_water_level",
        "args": ["--size", "64", "--roughness", "20",
                 "--zone", "craters:30:c=0.4,plains:70",
                 "--sea-level", "0.15", "--water-level", "0.35",
                 "--mesh", "--layer"],
        "desc": "Crater water at 0.35 while terrain floor is 0.15 (separate water-level)",
    },
    {
        "name": "05_multi_zone_presets",
        "args": ["--size", "64", "--roughness", "30",
                 "--zone", "mountains:20:h=2.5,s=2.5,forest:30:h=1.2,m=0.2,plains:30,craters:20:c=0.3",
                 "--mesh", "--layer"],
        "desc": "Multiple zone presets: mountains, forest, plains, craters with water",
    },
    {
        "name": "06_desert_oasis",
        "args": ["--size", "64", "--roughness", "40",
                 "--zone", "desert:75:m=-0.3,craters:25:c=0.25",
                 "--water-level", "0.30", "--season", "summer",
                 "--mesh", "--layer"],
        "desc": "Desert with crater oasis — water only inside crater zone",
    },
    {
        "name": "07_swamp_valley",
        "args": ["--size", "64", "--roughness", "20",
                 "--zone", "valley:30:c=0.15,h=0.8,m=0.2,swamp:20:f,m=0.4,h=0.8,forest:50:h=1.2,m=0.2",
                 "--water-level", "0.25",
                 "--mesh", "--layer"],
        "desc": "Swamp lowlands + valley depression + elevated forest",
    },
    {
        "name": "08_plateau_tundra",
        "args": ["--size", "64", "--roughness", "25",
                 "--zone", "plateau:25:f,b=0.25,plains:40,tundra:20:b=0.15,m=-0.2,r=0.03,craters:15:c=0.2",
                 "--water-level", "0.30", "--season", "winter",
                 "--mountain-level", "0.60", "--moisture-scale", "0.7",
                 "--mesh", "--layer"],
        "desc": "Plateau + tundra in winter with reduced moisture biome",
    },
    {
        "name": "09_placed_spacing",
        "args": ["--size", "64", "--roughness", "20",
                 "--zone", "plains:60,forest:40:h=1.2,m=0.2",
                 "--place", "house.obj:count=4,target=plains,mind=10,maxd=30",
                 "--road-type", "dirt", "--max-steepness", "0.2",
                 "--road-flatten", "4", "--road-smoothness", "2.0",
                 "--mesh"],
        "desc": "4 houses on plains with min 10-cell spacing, max 30-cell spread, smoothed dirt roads",
    },
    {
        "name": "10_twisty_highway",
        "args": ["--size", "64", "--roughness", "30",
                 "--zone", "mountains:30:h=2.0,s=2.0,plains:70",
                 "--place", "house.obj:count=3,target=plains,mind=8",
                 "--road-type", "highway", "--max-steepness", "0.12",
                 "--road-flatten", "5", "--road-smoothness", "2.5",
                 "--road-twist", "0.4",
                 "--mesh"],
        "desc": "Highway with 0.4 twist meander, strict 12% gradient, wide 5-cell flatten",
    },
    {
        "name": "11_arid_canyons",
        "args": ["--size", "64", "--roughness", "60",
                 "--zone", "desert:60:m=-0.3,canyons:30:h=2.0,s=3.0,craters:10:c=0.3",
                 "--sea-level", "0.10", "--water-level", "0.25",
                 "--moisture-scale", "0.5", "--season", "summer",
                 "--mesh", "--layer"],
        "desc": "Arid canyons with high steepness, rare crater water, low moisture biome",
    },
    {
        "name": "12_all_features",
        "args": ["--size", "128", "--roughness", "30",
                 "--zone", "mountains:20:h=2.5,s=2.5,forest:20:h=1.2,m=0.2,plains:30,craters:15:c=0.35,plateau:15:f,b=0.2",
                 "--water-level", "0.35",
                 "--mountain-level", "0.60", "--snow-level", "0.85", "--moisture-scale", "1.2",
                 "--season", "fall",
                 "--place", "house.obj:count=3,target=plains,mind=12",
                 "--place", "house.obj:count=2,target=plateau,mind=8",
                 "--road-type", "paved", "--max-steepness", "0.15",
                 "--road-flatten", "4", "--road-smoothness", "2.0", "--road-twist", "0.2",
                 "--mesh"],
        "desc": "ALL FEATURES: mountain/forest/plains/crater/plateau zones, placed houses, paved roads, biome tweaks",
    },
]

SHOWCASE = Path("showcase")

def run(cmd, desc, label=""):
    print(f"\n{'-'*55}")
    print(f"  [{label}] {desc}")
    print(f"{'-'*55}")
    result = subprocess.run(
        [sys.executable, "-B", "generate.py", "--output", str(SHOWCASE)] + cmd,
        capture_output=True, text=True
    )
    for line in result.stdout.splitlines():
        print(f"  {line}")
    if result.stderr:
        for line in result.stderr.splitlines():
            if "Warning" not in line:
                print(f"  {line}")

def rename_output(name):
    for pattern in ["landscape.glb", "landscape.obj", "landscape.mtl", "landscape_color.png",
                     "enhanced_landscape_analysis.png", "enhanced_landscape_3d.png",
                     "placement_data.json"]:
        src = SHOWCASE / pattern
        if src.exists():
            if "3d" in pattern:
                dst = SHOWCASE / f"{name}_3d.png"
            elif "analysis" in pattern:
                dst = SHOWCASE / f"{name}_analysis.png"
            elif "color" in pattern:
                dst = SHOWCASE / f"{name}_color.png"
            elif "placement" in pattern:
                dst = SHOWCASE / f"{name}_placement.json"
            else:
                ext = Path(pattern).suffix
                dst = SHOWCASE / f"{name}{ext}"
            src.rename(dst)
            print(f"    -> {dst.name}")

def main():
    SHOWCASE.mkdir(parents=True, exist_ok=True)
    print("=" * 52)
    print("   Landscape Generator — Showcase")
    print("=" * 52)
    for i, ex in enumerate(EXAMPLES, 1):
        run(ex["args"], ex["desc"], label=f"{i:02d}/{len(EXAMPLES)}")
        rename_output(ex["name"])

    print(f"\n{'='*55}")
    print(f"  Done. {len(EXAMPLES)} landscapes in '{SHOWCASE}/'")
    print(f"{'='*55}")

if __name__ == "__main__":
    main()
