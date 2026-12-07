from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
from scipy.ndimage import gaussian_filter, minimum_filter, distance_transform_edt

from terrain.params import EnhancedTerrainParams, Season, ZoneLayout, ZoneSpec, PlacementConfig, RoadConfig, RoadNetworkSpec, RoadType, TerrainFeature
from terrain.generator import TerrainGenerator
from terrain.biomes import BiomeColorMapper
from terrain.features import FeatureGenerator
from terrain.visualization import TerrainVisualizer


SEASON_CHOICES = {s.value: s for s in Season}


def _hill_shape_dist(dy: np.ndarray, dx: np.ndarray, shape: str, rng=None) -> np.ndarray:
    """Compute normalized distance from center for a given hill base shape."""
    if rng is None:
        rng = np.random
    if shape == "circle":
        return np.sqrt(dy * dy + dx * dx)
    elif shape == "oval":
        aspect = 1.0 + rng.random() * 2.0
        angle = rng.random() * np.pi
        cos_a, sin_a = np.cos(angle), np.sin(angle)
        rx = dx * cos_a - dy * sin_a
        ry = dx * sin_a + dy * cos_a
        return np.sqrt((rx * aspect) ** 2 + ry * ry)
    elif shape == "square":
        return np.maximum(np.abs(dy), np.abs(dx))
    elif shape == "diamond":
        return np.abs(dy) + np.abs(dx)
    else:
        return np.sqrt(dy * dy + dx * dx)


def _parse_shape_weights(weights_str: str, default_shape: str):
    """Parse 'circle:50,oval:30,square:20' into {shape: probability}."""
    if not weights_str:
        return {default_shape: 1.0}
    shapes = {}
    for part in weights_str.split(","):
        part = part.strip()
        if ":" in part:
            s, w = part.split(":", 1)
            shapes[s.strip()] = float(w)
        else:
            shapes[part] = 1.0
    total = sum(shapes.values())
    if total > 0:
        for s in shapes:
            shapes[s] /= total
    return shapes


def _rounded_falloff(d, roundness):
    """4th-order polynomial hill shape with zero slope at both ends.
    roundness=0 → smoothstep (gentle), roundness=3 → 95% height at 50% radius (very round)."""
    a = 2.4 * roundness
    b = 2.0 - 2.0 * a
    c = -1.0 - a - b
    return np.clip(a * d ** 4 + b * d ** 3 + c * d ** 2 + 1.0, 0, 1)


def _generate_zone_feature_mask(zone_mask, zone, seed):
    """Generate per-zone Voronoi-based feature mask and apply inside/outside bias.

    Returns a float32 mask (same shape as zone_mask) in [0, 1] clamped to the zone.
    """
    import cv2
    from scipy.spatial import Voronoi

    h, w = zone_mask.shape
    mask = np.zeros((h, w), dtype=np.float64)
    ys, xs = np.where(zone_mask)
    if len(ys) == 0:
        return mask

    fm_seed = (seed + hash(zone.name)) & 0xFFFFFFFF if not zone.fm_random else None
    rng = np.random.default_rng(fm_seed)
    base_cnt = max(4, int((w + h) / 2 * 0.02))
    num_points = max(4, int(base_cnt * zone.fm_scale))
    points = rng.random((num_points, 2)) * [w, h]
    try:
        vor = Voronoi(points)
    except Exception:
        return mask
    for region in vor.regions:
        if -1 in region or len(region) == 0:
            continue
        if rng.random() < 0.3:
            polygon = [vor.vertices[i] for i in region]
            if len(polygon) < 3:
                continue
            img = np.array(polygon)
            img = img * max(w, h) / max(vor.vertices.max(), 1e-6)
            cv2.fillPoly(mask, [img.astype(np.int32)], 1)
    mask *= zone_mask.astype(float)
    mask = gaussian_filter(mask, sigma=2.0)
    mask *= zone_mask.astype(float)

    if zone.fm_bias != 0:
        cy, cx = ys.mean(), xs.mean()
        yy_grid, xx_grid = np.meshgrid(np.arange(h, dtype=float), np.arange(w, dtype=float), indexing='ij')
        dist = np.sqrt((yy_grid - cy)**2 + (xx_grid - cx)**2)
        max_dist = dist[zone_mask].max()
        if max_dist > 0:
            norm_dist = dist / max_dist
            if zone.fm_bias < 0:
                weight = (1.0 - norm_dist) ** (1.0 + abs(zone.fm_bias) * 2.0)
            else:
                weight = norm_dist ** (1.0 + zone.fm_bias * 2.0)
            weight[~zone_mask] = 0
            mask *= weight

    m_max = mask.max()
    if m_max > 0:
        mask = mask / m_max
    return mask


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Procedural landscape generator with biomes, seasons, and features.",
    )
    p.add_argument("--seed", type=int, default=42, help="RNG seed (default: 42)")
    p.add_argument("--size", type=int, nargs="+", default=[512, 512],
                   help="Grid size as width height (e.g. 320 180) or just width for square (default: 512 512)")
    p.add_argument("--sea-level", type=float, default=None, help="Water level 0-1 (default: auto)")
    p.add_argument("--world-size", type=float, nargs="+", default=[500.0, 500.0],
                   help="World width and length in meters (e.g. 800 600) or just width for square (default: 500 500)")
    p.add_argument("--max-height", type=float, default=25.0, help="Max elevation in meters (default: 25)")
    p.add_argument("--thickness", type=float, default=5.0, help="Solid base thickness in meters (default: 5)")
    p.add_argument(
        "--season",
        choices=list(SEASON_CHOICES.keys()),
        default="summer",
        help="Season (default: summer)",
    )
    p.add_argument(
        "--output", type=str, default=".", help="Output directory (default: cwd)"
    )
    p.add_argument(
        "--density", type=float, default=0.1, help="Feature density (default: 0.1)"
    )
    p.add_argument(
        "--mesh", action="store_true", help="Export GLB mesh"
    )
    p.add_argument(
        "--roughness", type=float, default=None,
        help="0-100. Overrides most params: 0=flat walkable, 100=extreme rugged (default: custom)"
    )
    p.add_argument(
        "--zone", type=str, default=None,
        help="Zone layout e.g. 'plains:70,craters:30:c=0.2'. Water only in crater zones."
    )
    p.add_argument(
        "--layer", action="store_true",
        help="Export as single surface layer (no solid base)"
    )
    p.add_argument(
        "--export-obj", action="store_true",
        help="Export OBJ mesh with MTL and PNG texture"
    )
    p.add_argument(
        "--place", type=str, action="append", default=None,
        help="Place objects: 'path/to/model.glb:count=N,exclude=zoneA|zoneB,target=zoneC,minh=0,maxh=1'"
    )
    p.add_argument(
        "--road-type", choices=["dirt", "paved", "highway"], default="dirt",
        help="Road surface type for placed-object connections (default: dirt)"
    )
    p.add_argument(
        "--max-steepness", type=float, default=0.15,
        help="Max road gradient (rise/run) before switchbacks (default: 0.15)"
    )
    p.add_argument(
        "--road-flatten", type=int, default=3,
        help="Road flatten width in cells; wider = flatter cross-section (default: 3)"
    )
    p.add_argument(
        "--road-smoothness", type=float, default=1.5,
        help="Road length-smoothness factor; higher = smoother along road (default: 1.5)"
    )
    p.add_argument(
        "--road-twist", type=float, default=0.0,
        help="Road meander amount 0-1; higher = more curving path (default: 0)"
    )
    p.add_argument(
        "--mountain-level", type=float, default=None,
        help="Height threshold 0-1 where mountains begin (default: 0.7)"
    )
    p.add_argument(
        "--snow-level", type=float, default=None,
        help="Height threshold 0-1 where snow begins (default: 0.85)"
    )
    p.add_argument(
        "--snow-elevation", type=float, default=None,
        help="Snow line in meters (overrides --snow-level if set)"
    )
    p.add_argument(
        "--beach-level", type=float, default=None,
        help="Height threshold 0-1 where beach begins (default: 0.38)"
    )
    p.add_argument(
        "--green-level", type=float, default=None,
        help="Height threshold 0-1 where vegetation begins (default: 0.55)"
    )
    p.add_argument(
        "--moisture-scale", type=float, default=None,
        help="Moisture multiplier for biome variation (default: 1.0)"
    )
    p.add_argument(
        "--water-level", type=float, default=None,
        help="Water fill height for crater pools 0-0.25 (default: same as sea-level, capped at 0.25)"
    )
    p.add_argument(
        "--smoothness", type=float, default=0.0,
        help="Global terrain smoothness 0-10; higher = more blur (default: 0)"
    )
    p.add_argument(
        "--base-radius", type=float, default=0.5,
        help="Default hill base radius 0-1 as fraction of zone extent (default: 0.5)"
    )
    p.add_argument(
        "--peak", type=float, default=0.0,
        help="Default peak magnitude for zones (default: 0)"
    )
    p.add_argument(
        "--peak-steepness", type=float, default=1.0,
        help="Default peak steepness for zones; <1=gentle >1=steep (default: 1)"
    )
    p.add_argument(
        "--peak-flatness", type=float, default=0.0,
        help="Default peak flatness 0-1; 0=sharp peak 1=flat cylinder (default: 0)"
    )
    p.add_argument(
        "--peak-roundness", type=float, default=0.0,
        help="Default peak roundness 0-3; 0=sharp/flat 1=hemisphere 3=smooth dome (default: 0)"
    )
    p.add_argument(
        "--base-shape", type=str, default="circle",
        help="Default hill base shape: circle, oval, square, diamond (default: circle)"
    )
    p.add_argument(
        "--shape-weights", type=str, default="",
        help="Shape probability mix e.g. 'circle:50,oval:30,square:20' (default: use --base-shape)"
    )
    p.add_argument(
        "--hill-count", type=int, default=1,
        help="Number of hills per zone (default: 1)"
    )
    p.add_argument(
        "--hill-amplitude", type=float, default=1.0,
        help="Global hill peak multiplier 0-3 (default: 1)"
    )
    p.add_argument(
        "--road-edge-blend", type=float, default=0.0,
        help="Smooth road edge transition in cells; 0=sharp cut (default: 0)"
    )
    p.add_argument(
        "--road-paint", type=float, default=1.0,
        help="Road color overlay opacity 0-1; 0=terrain colors (default: 1.0)"
    )
    p.add_argument(
        "--place-edge-margin", type=int, default=0,
        help="Minimum distance from terrain edge for placements, in cells (default: 0)"
    )
    p.add_argument(
        "--place-min-dist", type=int, default=0,
        help="Minimum distance between placements, in cells (default: 0)"
    )
    p.add_argument(
        "--fixed-placements", type=str, default=None,
        help="Path to per_placements.json with exact grid positions and rotations (skips auto-scatter)"
    )
    p.add_argument(
        "--road-spec", type=str, action="append", default=None,
        help="Road network spec: 'network=1,type=highway,steep=0.1,width=4,...' (repeatable)"
    )
    p.add_argument(
        "--noise-octaves", type=int, default=None,
        help="Number of noise octaves (default: auto from roughness)"
    )
    p.add_argument(
        "--noise-persistence", type=float, default=None,
        help="Noise amplitude decay per octave 0-1 (default: auto from roughness)"
    )
    p.add_argument(
        "--noise-lacunarity", type=float, default=None,
        help="Noise frequency multiplier per octave (default: auto from roughness)"
    )
    p.add_argument(
        "--noise-frequency", type=float, default=None,
        help="Base noise frequency (default: auto from roughness)"
    )
    p.add_argument(
        "--noise-randomize", action="store_true",
        help="Randomize noise parameters and seed on each generation"
    )
    p.add_argument(
        "--seed-off", action="store_true",
        help="Flat base noise (octaves=0); zones still apply hills. Use with --roughness for flat base with zones."
    )
    p.add_argument(
        "--noise-jitter", type=float, default=None,
        help="Gaussian noise std added per octave 0-0.5 (default: 0.08)"
    )
    p.add_argument(
        "--noise-sigma", type=float, default=None,
        help="Gaussian blur sigma on raw noise 0-5 (default: 1.0)"
    )
    p.add_argument(
        "--feature-intensity", type=float, default=None,
        help="Multiplier for all feature height modifiers 0-2 (default: 1.0)"
    )
    p.add_argument(
        "--feature-height", type=float, default=None,
        help="Max feature height as fraction of terrain range 0-1 (default: 0.15)"
    )
    p.add_argument(
        "--renormalize-after-zones", action="store_true", default=True,
        help="Renormalize height map to 0-1 after zone/hill modifications"
    )
    p.add_argument(
        "--no-renormalize-after-zones", action="store_false", dest="renormalize_after_zones",
        help="Skip post-zone renormalization (preserve absolute heights)"
    )
    p.add_argument(
        "--zone-blend", type=float, default=0.0,
        help="Smooth inter-zone boundaries by blending heights within this radius (pixels)"
    )
    p.add_argument(
        "--domain-warping", type=float, default=0.0,
        help="Domain warping intensity 0-1; higher = more mesh distortion"
    )
    p.add_argument(
        "--zone-edge-displacement", type=float, default=0.0,
        help="Displace mesh vertices at zone boundaries (0=off, 1=max). Uses distance to zone edge."
    )
    p.add_argument(
        "--disable-features", action="store_true",
        help="Skip all Voronoi-based feature masks (mountain, forest, etc.)"
    )
    return p.parse_args()


def _build_settings(args, w, h, world_w, world_h) -> dict:
    zones_out = []
    if args.zone:
        zl = ZoneLayout.parse(args.zone)
        for z in zl.zones:
            # Build options string from zone attributes
            opts_parts = []
            for field, short in [
                ("peak", "pk"), ("peak_steepness", "ps"), ("peak_flatness", "pf"),
                ("peak_roundness", "pr"), ("base_radius", "br"), ("base_shape", "bs"),
                ("shape_weights", "sw"), ("hill_count", "hc"), ("hill_amplitude", "ha"),
                ("steepness", "s"), ("roughness_noise", "r"), ("height_bias", "b"),
                ("moisture_bias", "m"), ("height_multiplier", "h"), ("noise_strength", "ns"),
                ("zone_noise_sigma", "zns"), ("smoothness", "smo"), ("domain_warping", "dw"),
                ("crater_depth", "c"), ("crater_water_fill", "cw"), ("crater_steepness", "cs"),
                ("contiguous", "ctg"), ("random_location", "rl"), ("match_base", "mb"),
                ("base_blend", "mbs"), ("drop_strength", "eds"), ("no_valleys", "nv"),
                ("steepness_always", "sa"), ("max_steepness", "ms"), ("edge_max_steepness", "ems"),
                ("fm_scale", "fms"), ("fm_intensity", "fmi"), ("fm_bias", "fmb"),
                ("fm_random", "fmr"), ("water_paint_only", "wp"), ("is_water", "iswater"),
                ("lake_depth", "ld"), ("lake_slope", "ls"), ("lake_bed", "lb"),
                ("lake_edge", "le"), ("lake_radius", "lr"), ("clump_scale", "cl"),
                ("avg_clump_size", "acs"), ("min_clump_size", "mcs"),
                ("force_full_percentage", "ffp"), ("lake_noise", "ln"),
            ]:
                val = getattr(z, field, None)
                if val is not None and val != getattr(ZoneSpec, field, None):
                    # Use default comparison
                    default = getattr(ZoneSpec, field)
                    if isinstance(default, float):
                        if abs(val - default) > 0.001:
                            opts_parts.append(f"{short}={val:.2f}")
                    elif isinstance(default, int):
                        if val != default:
                            opts_parts.append(f"{short}={val}")
                    elif isinstance(default, bool):
                        if val != default:
                            opts_parts.append(f"{short}=1" if val else f"{short}=0")
                    elif isinstance(default, str):
                        if val != default:
                            opts_parts.append(f"{short}={val}")
            zones_out.append({"name": z.name, "pct": str(z.pct), "options": ",".join(opts_parts)})
    places_out = []
    place_specs = []
    if args.place:
        for spec in args.place:
            place_specs.append(spec)
            pc = PlacementConfig.parse(spec)
            places_out.append({
                "model": pc.source, "count": str(pc.count),
                "target": "|".join(pc.target_zones) if pc.target_zones else "",
                "exclude": "|".join(pc.exclude_zones) if pc.exclude_zones else "",
                "minh": str(pc.min_height) if pc.min_height else "",
                "maxh": str(pc.max_height) if pc.max_height < 1.0 else "",
                "mind": str(pc.min_distance) if pc.min_distance else "0",
                "maxd": str(pc.max_distance) if pc.max_distance else "0",
                "edge": str(pc.edge_margin) if pc.edge_margin else "0",
                "scale": f"{pc.scale:.2f}",
            })
    return {
        "version": 1,
        "output_name": os.path.splitext(os.path.basename(args.output))[0] if args.output != "." else "landscape",
        "output_dir": os.path.abspath(args.output),
        "size_w": w, "size_h": h,
        "roughness": args.roughness if args.roughness is not None else 30,
        "season": args.season,
        "sea_level": args.sea_level if args.sea_level is not None else 0.35,
        "water_level": args.water_level if args.water_level is not None else 0.25,
        "beach_level": args.beach_level if args.beach_level is not None else 0.38,
        "green_level": args.green_level if args.green_level is not None else 0.55,
        "world_width": world_w, "world_length": world_h,
        "max_height": args.max_height, "thickness": args.thickness,
        "density": args.density, "seed": args.seed,
        "smoothness": args.smoothness,
        "noise_randomize": args.noise_randomize,
        "noise_octaves": args.noise_octaves if args.noise_octaves is not None else 4,
        "noise_persistence": args.noise_persistence if args.noise_persistence is not None else 0.34,
        "noise_lacunarity": args.noise_lacunarity if args.noise_lacunarity is not None else 1.73,
        "noise_frequency": args.noise_frequency if args.noise_frequency is not None else 2.85,
        "noise_jitter": args.noise_jitter if args.noise_jitter is not None else 0.08,
        "noise_sigma": args.noise_sigma if args.noise_sigma is not None else 1.0,
        "seed_off": args.seed_off,
        "feature_intensity": args.feature_intensity if args.feature_intensity is not None else 1.0,
        "disable_features": args.disable_features,
        "mountain_level": args.mountain_level if args.mountain_level is not None else 0.7,
        "snow_level": args.snow_level if args.snow_level is not None else 0.85,
        "snow_elevation": args.snow_elevation,
        "moisture_scale": args.moisture_scale if args.moisture_scale is not None else 1.0,
        "base_radius": args.base_radius, "peak": args.peak,
        "peak_steepness": args.peak_steepness, "base_shape": args.base_shape,
        "shape_weights": args.shape_weights, "hill_count": args.hill_count,
        "hill_amplitude": args.hill_amplitude,
        "road_type": args.road_type, "max_steepness": args.max_steepness,
        "road_flatten": args.road_flatten, "road_smoothness": args.road_smoothness,
        "road_twist": args.road_twist, "road_edge_blend": args.road_edge_blend,
        "road_paint": args.road_paint,
        "place_edge_margin": args.place_edge_margin,
        "place_min_dist": args.place_min_dist,
        "export_mesh": args.mesh, "layer_only": args.layer,
        "export_obj": args.export_obj,
        "zones": zones_out,
        "placements": places_out,
        "placement_specs": place_specs,
    }


def main() -> None:
    args = parse_args()
    os.makedirs(args.output, exist_ok=True)

    if len(args.size) == 1:
        args.size = (args.size[0], args.size[0])
    else:
        args.size = (args.size[0], args.size[1])
    w, h = args.size

    if len(args.world_size) == 1:
        args.world_size = (args.world_size[0], args.world_size[0])
    else:
        args.world_size = (args.world_size[0], args.world_size[1])
    world_w, world_h = args.world_size
    scale_x = world_w / (w - 1)
    scale_z = world_h / (h - 1)

    if args.roughness is not None:
        params = EnhancedTerrainParams.from_roughness(args.roughness, size=args.size)
        params.season = SEASON_CHOICES[args.season]
        if args.sea_level is not None:
            params.sea_level = args.sea_level
        if args.mountain_level is not None:
            params.mountain_level = args.mountain_level
        if args.snow_level is not None:
            params.snow_level = args.snow_level
        if args.moisture_scale is not None:
            params.moisture_scale = args.moisture_scale
        if args.water_level is not None:
            params.water_level = args.water_level
        if args.beach_level is not None:
            params.beach_level = args.beach_level
        if args.green_level is not None:
            params.green_level = args.green_level
        s = params.scale_from_roughness(args.roughness)
        ws = s["world_size"]
        args.world_size = (ws, ws)
        args.max_height = s["max_height"]
        args.thickness = s["thickness"]
    else:
        params = EnhancedTerrainParams(
            size=args.size,
            season=SEASON_CHOICES[args.season],
            feature_density=args.density,
            sea_level=args.sea_level if args.sea_level is not None else 0.35,
            water_level=args.water_level if args.water_level is not None else 0.25,
            beach_level=args.beach_level if args.beach_level is not None else 0.38,
            green_level=args.green_level if args.green_level is not None else 0.55,
            mountain_level=args.mountain_level if args.mountain_level is not None else 0.7,
            snow_level=args.snow_level if args.snow_level is not None else 0.85,
            moisture_scale=args.moisture_scale if args.moisture_scale is not None else 1.0,
        )

    params.water_level = max(0.0, params.water_level)

    if args.snow_elevation is not None and args.max_height > 0:
        params.snow_level = min(1.0, args.snow_elevation / args.max_height)
        args.snow_level = params.snow_level

    if args.noise_randomize:
        rng = np.random.default_rng()
        args.seed = int(rng.integers(0, 2**31))
        args.noise_octaves = int(rng.uniform(2, 9))
        args.noise_persistence = round(rng.uniform(0.1, 0.7), 2)
        args.noise_lacunarity = round(rng.uniform(1.0, 3.0), 2)
        args.noise_frequency = round(rng.uniform(1.0, 8.0), 2)

    if args.seed_off:
        args.noise_octaves = 0
        args.smoothness = 0
        args.noise_jitter = 0
        args.noise_sigma = 0

    if args.noise_octaves is not None:
        params.octaves = args.noise_octaves
    if args.noise_persistence is not None:
        params.persistence = args.noise_persistence
    if args.noise_lacunarity is not None:
        params.lacunarity = args.noise_lacunarity
    if args.noise_frequency is not None:
        params.base_frequency = args.noise_frequency
    if args.noise_jitter is not None:
        params.noise_jitter = args.noise_jitter
    if args.noise_sigma is not None:
        params.noise_sigma = args.noise_sigma

    gen = TerrainGenerator(params, seed=args.seed)
    biome_mapper = BiomeColorMapper(params)
    feat_gen = FeatureGenerator(params, gen)
    if args.roughness is not None:
        feat_gen.adjust_for_roughness(args.roughness)
    viz = TerrainVisualizer(params, biome_mapper, output_dir=args.output)

    print(f"Generating terrain (size={args.size[0]}x{args.size[1]}, season={args.season}) ...")

    height_map = gen.generate_fractal_noise()
    moisture_map = gen.generate_fractal_noise()

    height_map, moisture_map = feat_gen.apply_seasonal_effects(height_map, moisture_map)

    feature_masks = {}
    fi = args.feature_intensity if args.feature_intensity is not None else 1.0
    fh = args.feature_height if args.feature_height is not None else 0.15
    if not args.disable_features:
        for name, feature in feat_gen.features.items():
            feature_masks[name] = feat_gen.generate_feature_mask(feature)
            height_map += feature_masks[name] * feature.height_modifier * fi
            moisture_map += feature_masks[name] * feature.moisture_modifier * fi
        # Cap total feature contribution to fh fraction of BASE terrain range
        base_min = height_map.min()
        base_max = height_map.max()
        feat_contrib = sum(m * f.height_modifier * fi for m, f in zip(feature_masks.values(), feat_gen.features.values()))
        max_feat = feat_contrib.max()
        min_feat = feat_contrib.min()
        if max_feat - min_feat > (base_max - base_min) * fh:
            scale = (base_max - base_min) * fh / (max_feat - min_feat)
            height_map -= feat_contrib
            height_map += feat_contrib * scale

    height_map = (height_map - height_map.min()) / max(height_map.max() - height_map.min(), 1e-8)
    if args.smoothness > 0:
        height_map = gaussian_filter(height_map, sigma=args.smoothness)
    moisture_map = moisture_map * params.moisture_scale
    moisture_map = moisture_map.clip(0, 1)

    zone_mask = None
    zone_names = None
    water_mask = None
    swamp_mask = None
    no_valleys_zones = []
    if args.zone is not None:
        zl = ZoneLayout.parse(args.zone)
        zone_mask = zl.generate_mask(params.size, seed=args.seed + 10000)
        zone_names = [z.name for z in zl.zones]
        water_mask = np.zeros_like(height_map, dtype=bool)
        swamp_mask = np.zeros_like(height_map, dtype=bool)
        # Pre-generate extra noise for zones with noise_strength
        extra_noise_map = None
        if any(z.noise_strength != 0 for z in zl.zones):
            extra_gen = TerrainGenerator(params, seed=args.seed + 9999)
            extra_noise_map = extra_gen.generate_fractal_noise()
            extra_noise_map = (extra_noise_map - 0.5) * 2  # center around 0
        for i, zone in enumerate(zl.zones):
            r = zone_mask == i
            if getattr(zone, 'no_valleys', False):
                no_valleys_zones.append((r.copy(), height_map[r].copy()))
            height_map[r] += zone.height_bias
            moisture_map[r] += zone.moisture_bias
            if zone.height_multiplier != 1.0:
                height_map[r] = height_map[r] * zone.height_multiplier
            if zone.steepness != 1.0 and (zone.steepness_always or (zone.steepness > 1.0 and zone.height_multiplier > 1.0)):
                mh = height_map[r].mean()
                height_map[r] = mh + (height_map[r] - mh) * zone.steepness
            if zone.roughness_noise > 0:
                cnt = r.sum()
                rng = np.random.default_rng(args.seed + i)
                height_map[r] += rng.normal(0, zone.roughness_noise, cnt)
            if zone.noise_strength != 0 and extra_noise_map is not None:
                zone_noise = extra_noise_map[r]
                if getattr(zone, 'zone_noise_sigma', 0) > 0:
                    ntmp = np.zeros_like(height_map)
                    ntmp[r] = zone_noise
                    ntmp = gaussian_filter(ntmp, sigma=zone.zone_noise_sigma)
                    zone_noise = ntmp[r]
                height_map[r] += zone.noise_strength * zone_noise
            if zone.fm_intensity != 0:
                fm = _generate_zone_feature_mask(r, zone, args.seed)
                height_map[r] += zone.fm_intensity * fm[r]
            if zone.flatten:
                height_map[r] = height_map[r].mean()
            if zone.crater_depth > 0:
                ys, xs = np.where(r)
                if zone.world_x is not None:
                    cy, cx = zone.world_z / scale_z, zone.world_x / scale_x
                else:
                    cy, cx = ys.mean(), xs.mean()
                dist = np.sqrt((ys - cy)**2 + (xs - cx)**2)
                max_d = dist.max()
                if max_d > 0:
                    falloff = (1.0 - dist / max_d) ** zone.crater_steepness
                    height_map[ys, xs] -= zone.crater_depth * falloff
                bottom = height_map[ys, xs].min()
                crater_water_level = bottom + zone.crater_depth * zone.crater_water_fill
                pool = height_map[ys, xs] < crater_water_level
                py, px = ys[pool], xs[pool]
                moisture_map[py, px] = 1.0
                water_mask[py, px] = True
            if zone.peak != 0 and zone.hill_count > 0:
                shapes = _parse_shape_weights(zone.shape_weights, zone.base_shape)
                hc = zone.hill_count
                zrng = np.random.default_rng(args.seed + i + 999)
                peak_amp = zone.peak / hc * zone.hill_amplitude

                def _apply_hill(hy, hx, pts_ys, pts_xs):
                    """Apply one hill centered at (hy,hx) affecting given pixels."""
                    max_d = np.sqrt((pts_ys - hy)**2 + (pts_xs - hx)**2).max()
                    eff_r = max_d * max(0.01, zone.base_radius)
                    shape = zrng.choice(list(shapes.keys()), p=list(shapes.values()))
                    dist = _hill_shape_dist(pts_ys - hy, pts_xs - hx, shape, zrng)
                    inside = dist <= eff_r
                    if inside.any() and eff_r > 0:
                        norm_d = dist[inside] / eff_r
                        flatness = getattr(zone, 'peak_flatness', 0.0)
                        roundness = getattr(zone, 'peak_roundness', 0.0)
                        if flatness > 0:
                            flat_radius = flatness
                            if roundness > 0:
                                t = np.clip((norm_d - flat_radius) / (1.0 - flat_radius), 0, 1)
                                falloff = np.where(norm_d < flat_radius, 1.0, _rounded_falloff(t, roundness))
                            else:
                                safe_base = np.maximum(1.0 - (norm_d - flat_radius) / (1.0 - flat_radius), 1e-10)
                                falloff = np.where(norm_d < flat_radius, 1.0, safe_base ** zone.peak_steepness)
                        elif roundness > 0:
                            falloff = _rounded_falloff(norm_d, roundness)
                        else:
                            falloff = np.maximum(1.0 - norm_d, 1e-10) ** zone.peak_steepness
                        if zone.edge_max_steepness < 1.0:
                            threshold = zone.edge_max_steepness
                            t = np.clip((norm_d - threshold) / (1.0 - threshold + 1e-8), 0, 1)
                            edge_factor = 1.0 - t
                            falloff *= edge_factor
                        height_map[pts_ys[inside], pts_xs[inside]] += peak_amp * falloff

                if not zone.contiguous and zone.world_x is None:
                    # Scattered zone: create a round hill per connected component
                    from scipy.ndimage import label
                    labeled, n_features = label(r)
                    for comp_id in range(1, n_features + 1):
                        comp = labeled == comp_id
                        comp_ys, comp_xs = np.where(comp)
                        if len(comp_ys) < 4:
                            continue
                        comp_cy, comp_cx = comp_ys.mean(), comp_xs.mean()
                        _apply_hill(comp_cy, comp_cx, comp_ys, comp_xs)
                else:
                    ys, xs = np.where(r)
                    if zone.world_x is not None:
                        cy, cx = zone.world_z / scale_z, zone.world_x / scale_x
                    else:
                        cy, cx = ys.mean(), xs.mean()
                    _apply_hill(cy, cx, ys, xs)
            if zone.is_water:
                moisture_map[r] = 1.0
                if zone.lake_depth > 0:
                    ys, xs = np.where(r)
                    if len(ys) > 0:
                        if zone.name == "lake2":
                            # ── Zone-mask-based lake ──────────────────────
                            # Blends toward water level at center (guarantees
                            # visible water), seamless at boundary (falloff=0).
                                # Fractal character is preserved via noise variation
                                # on the target depth and optional lake_noise.
                                edge = max(0.1, zone.lake_edge)
                                non_zone = np.ones_like(r, dtype=bool)
                                non_zone[r] = False
                                dist_to_edge = distance_transform_edt(r)
                                max_dist = dist_to_edge[r].max()
                                min_dist = dist_to_edge[r].min()  # 1 at boundary
                                if max_dist > min_dist:
                                    # Perturb distance field with noise
                                    rng_d = np.random.default_rng(args.seed + i + 333)
                                    d_raw = rng_d.normal(0, 1, (h, w))
                                    d_sigma = max(5.0, max_dist * 0.12)
                                    d_noise = gaussian_filter(d_raw, sigma=d_sigma)
                                    d_noise = d_noise / max(d_noise.std(), 1e-8)
                                    dist_pert = dist_to_edge * (1.0 + 0.3 * d_noise)
                                    dist_pert = dist_pert.clip(0)
                                    # Normalize: 0 at boundary, 1 at center
                                    d = (dist_pert[ys, xs] - min_dist) / (max_dist - min_dist + 1e-8)
                                    d = d.clip(0, 1)

                                t = np.clip(d ** (1.0 / edge), 0, 1)
                                falloff = 3.0 * t**2 - 2.0 * t**3
                                # lake_bed: cells near center get max blend
                                if zone.lake_bed > 0:
                                    falloff[d > (1.0 - zone.lake_bed)] = 1.0
                                # Noise for depth variation
                                rng = np.random.default_rng(args.seed + i + 999)
                                raw = rng.normal(0, 1, (h, w))
                                nsig = max(3.0, max_dist * 0.15)
                                noise = gaussian_filter(raw, sigma=nsig)
                                nstd = max(noise.std(), 1e-8)
                                noise = noise / nstd * 0.4 + 1.0
                                noise = noise.clip(0.2, 1.8)
                                # Target blend: water level at center → original at edge
                                mid_water = params.beach_level
                                target_depth = mid_water - zone.lake_depth * noise[ys, xs]
                                target = height_map[ys, xs] + (target_depth - height_map[ys, xs]) * falloff
                                height_map[ys, xs] = target

                                # Extra high-frequency noise in lake2 zone
                                if zone.lake_noise > 0:
                                    rng_r = np.random.default_rng(args.seed + i + 555)
                                    rn_raw = rng_r.normal(0, 1, (h, w))
                                    rn = gaussian_filter(rn_raw, sigma=2.0)
                                    height_map[ys, xs] += zone.lake_noise * rn[ys, xs] * falloff

                                # lake_slope: smooth terrain to limit steepness
                                if zone.lake_slope > 0:
                                    sigma = zone.lake_slope * 2.0
                                    blurred = gaussian_filter(height_map, sigma=sigma)
                                    blend_max = np.clip(zone.lake_slope * 0.15, 0, 0.6)
                                    blend = d * blend_max
                                    height_map[ys, xs] = height_map[ys, xs] * (1.0 - blend) + blurred[ys, xs] * blend

                                pool = r & (height_map <= mid_water)
                                water_mask[pool] = True
                        else:
                            # ── Circle-based lake ─────────────────────────
                            cy, cx = ys.mean(), xs.mean()
                            radius = np.sqrt(len(ys) / np.pi) * 1.15 * max(0.1, zone.lake_radius)

                            rng = np.random.default_rng(args.seed + i + 999)
                            raw = rng.normal(0, 1, (h, w))
                            nsig = max(3.0, radius * 0.2)
                            noise = gaussian_filter(raw, sigma=nsig)
                            nstd = max(noise.std(), 1e-8)
                            noise = noise / nstd * 0.4 + 1.0
                            noise = noise.clip(0.2, 1.8)

                            rng_b = np.random.default_rng(args.seed + i + 777)
                            bn_raw = rng_b.normal(0, 1, (h, w))
                            bn = gaussian_filter(bn_raw, sigma=max(2.0, radius * 0.08))
                            bn = bn / max(bn.std(), 1e-8)
                            eff_r = radius * (1.0 + 0.12 * bn)
                            eff_r = eff_r.clip(radius * 0.2, radius * 3.0)

                            edge = max(0.1, zone.lake_edge)
                            falloff_range = 1.0 + max(0.1, zone.lake_slope)

                            cy_int, cx_int = int(round(cy)), int(round(cx))
                            yy, xx = np.ogrid[:h, :w]
                            dist_all = np.sqrt((yy - cy_int)**2 + (xx - cx_int)**2)
                            norm_eff = dist_all / eff_r
                            lake_mask = norm_eff < falloff_range
                            ly, lx = np.where(lake_mask)
                            bowl_norm = norm_eff[ly, lx]
                            bowl_t = np.clip((bowl_norm / falloff_range) ** (1.0 / edge), 0, 1)
                            bowl_falloff = 1.0 - (3.0 * bowl_t**2 - 2.0 * bowl_t**3)
                            if zone.lake_bed > 0:
                                bowl_falloff[bowl_norm < zone.lake_bed] = 1.0
                            bowl_displacement = zone.lake_depth * bowl_falloff * noise[ly, lx]
                            height_map[ly, lx] -= bowl_displacement

                            mid_water = params.beach_level
                            pool = np.zeros_like(height_map, dtype=bool)
                            pool[ly, lx] = height_map[ly, lx] <= mid_water
                            water_mask[pool] = True
                else:
                    mid_water = params.beach_level
                    height_map[r] = mid_water
                    water_mask[r] = True
            if zone.water_paint_only and zone.lake_depth == 0:
                ys, xs = np.where(r)
                zone_mean = height_map[r].mean()
                height_map[r] = zone_mean
                if zone.roughness_noise > 0:
                    rng = np.random.default_rng(args.seed + i + 777)
                    noise_2d = np.zeros_like(height_map)
                    noise_2d[r] = rng.normal(0, zone.roughness_noise, r.sum())
                    noise_2d = gaussian_filter(noise_2d, sigma=3.0)
                    height_map[r] += noise_2d[r]
                swamp_mask[r] = True
                local_min = height_map[r].min()
                local_max = height_map[r].max()
                lrange = max(local_max - local_min, 1e-8)
                cutoff = local_min + lrange * zone.swamp_water_level
                pool = r & (height_map <= cutoff)
                mid_water = params.beach_level
                height_map[pool] = mid_water
                water_mask[pool] = True
                moisture_map[pool] = 1.0
            if zone.min_height > 0 or zone.max_height < 1.0:
                z_vals = height_map[r]
                zmin, zmax = z_vals.min(), z_vals.max()
                zr = max(zmax - zmin, 1e-8)
                height_map[r] = zone.min_height + (z_vals - zmin) / zr * (zone.max_height - zone.min_height)
            if getattr(zone, 'smoothness', 0) > 0:
                blurred = gaussian_filter(height_map, sigma=zone.smoothness)
                height_map[r] = blurred[r]
            if getattr(zone, 'match_base', False) and zone.base_blend > 0:
                dist, idx = distance_transform_edt(r, return_indices=True)
                bw = max(5.0, zone.base_blend)
                ds = getattr(zone, 'drop_strength', 1.0)
                t = np.clip(dist / (bw * max(ds, 0.1)), 0, 1)
                smooth = t * t * (3 - 2 * t)
                edge_target = height_map[idx[0], idx[1]]
                weight = 1.0 - smooth[r]
                height_map[r] = height_map[r] * (1.0 - weight) + edge_target[r] * weight
            if zone.max_steepness < 1.0:
                m = height_map[r].mean()
                height_map[r] = m + (height_map[r] - m) * zone.max_steepness
        moisture_map = moisture_map.clip(0, 1)
        print(f"  Zones: {args.zone}")
    else:
        moisture_map = moisture_map.clip(0, 1)
        if args.peak != 0 and args.hill_count > 0 and args.hill_amplitude > 0:
            h, w = height_map.shape
            ys, xs = np.indices((h, w))
            ys = ys.ravel()
            xs = xs.ravel()
            cy, cx = h / 2, w / 2
            max_d = np.sqrt((ys - cy) ** 2 + (xs - cx) ** 2).max()
            shapes = _parse_shape_weights(args.shape_weights, args.base_shape)
            hc = args.hill_count
            nrng = np.random.default_rng(args.seed + 999)
            eff_r = max_d * max(0.01, args.base_radius)
            peak_amp = args.peak / hc * args.hill_amplitude
            for _ in range(hc):
                if hc > 1:
                    idx = nrng.integers(0, len(ys))
                    hy, hx = int(ys[idx]), int(xs[idx])
                else:
                    hy, hx = int(cy), int(cx)
                shape = nrng.choice(list(shapes.keys()), p=list(shapes.values()))
                dist = _hill_shape_dist(ys - hy, xs - hx, shape, nrng)
                inside = dist <= eff_r
                h_flat = height_map.ravel()
                if inside.any() and eff_r > 0:
                    norm_d = dist[inside] / eff_r
                    flatness = args.peak_flatness
                    roundness = args.peak_roundness
                    if flatness > 0:
                        flat_radius = flatness
                        if roundness > 0:
                            t = np.clip((norm_d - flat_radius) / (1.0 - flat_radius), 0, 1)
                            falloff = np.where(norm_d < flat_radius, 1.0, _rounded_falloff(t, roundness))
                        else:
                            safe_base = np.maximum(1.0 - (norm_d - flat_radius) / (1.0 - flat_radius), 1e-10)
                            falloff = np.where(norm_d < flat_radius, 1.0, safe_base ** args.peak_steepness)
                    elif roundness > 0:
                        falloff = _rounded_falloff(norm_d, roundness)
                    else:
                        falloff = np.maximum(1.0 - norm_d, 1e-10) ** args.peak_steepness
                    h_flat[inside] += peak_amp * falloff
            height_map = h_flat.reshape(h, w)

    # Renormalize after all zone/hill modifications so biome thresholds work correctly
    renorm_was_applied = False
    if args.renormalize_after_zones:
        _mn, _mx = height_map.min(), height_map.max()
        height_map = (height_map - _mn) / max(_mx - _mn, 1e-8)
        renorm_was_applied = True

    # Apply no_valleys AFTER renormalization so the clamp isn't undone by rescaling
    if renorm_was_applied and no_valleys_zones:
        for r, base_h in no_valleys_zones:
            renorm_base = (base_h - _mn) / max(_mx - _mn, 1e-8)
            height_map[r] = np.maximum(height_map[r], renorm_base)
    elif no_valleys_zones:
        for r, base_h in no_valleys_zones:
            height_map[r] = np.maximum(height_map[r], base_h)

    # Smooth inter-zone boundaries
    if args.zone_blend > 0 and zone_mask is not None:
        edge = np.zeros(zone_mask.shape, dtype=bool)
        edge[:-1] |= zone_mask[:-1] != zone_mask[1:]
        edge[1:] |= zone_mask[:-1] != zone_mask[1:]
        edge[:, :-1] |= zone_mask[:, :-1] != zone_mask[:, 1:]
        edge[:, 1:] |= zone_mask[:, :-1] != zone_mask[:, 1:]
        if edge.any():
            dist = distance_transform_edt(~edge)
            bw = args.zone_blend
            t = np.clip(1.0 - dist / bw, 0, 1)
            t = t * t * (3 - 2 * t)
            if t.any():
                smoothed = gaussian_filter(height_map, sigma=bw * 0.4)
                height_map = height_map * (1.0 - t) + smoothed * t

    # Zone edge displacement: push/pull vertices at zone boundaries
    if args.zone_edge_displacement != 0.0 and zone_mask is not None:
        edge = np.zeros(zone_mask.shape, dtype=bool)
        edge[:-1] |= zone_mask[:-1] != zone_mask[1:]
        edge[1:] |= zone_mask[:-1] != zone_mask[1:]
        edge[:, :-1] |= zone_mask[:, :-1] != zone_mask[:, 1:]
        edge[:, 1:] |= zone_mask[:, :-1] != zone_mask[:, 1:]
        if edge.any():
            dist = distance_transform_edt(~edge)
            # Normalize distance: 0 at edge, 1 at max range
            max_dist = np.max(dist[edge])
            if max_dist > 0:
                t = np.clip(1.0 - dist / max_dist, 0, 1)
                t = t * t * (3 - 2 * t)
                # Displacement: positive = raise, negative = lower
                height_map += args.zone_edge_displacement * t * (height_map.max() - height_map.min())
        
    if water_mask is None:
        water_mask = height_map <= params.sea_level
    else:
        water_mask = water_mask | (height_map <= params.sea_level)

    placements = None
    placement_models = []
    road_mask = None
    road_color = None
    road_layers = []
    color_map = None
    if args.place:
        # Parse per-network road specs
        road_specs = {}
        if args.road_spec:
            for spec in args.road_spec:
                rns = RoadNetworkSpec.parse(spec)
                road_specs[rns.network] = rns
        default_road_cfg = RoadConfig(
            type=RoadType(args.road_type),
            max_steepness=args.max_steepness,
            flatten_width=args.road_flatten,
            smoothness=args.road_smoothness,
            twist=args.road_twist,
        )
        placements = []
        road_placements = []  # fallback for network 0 / no network
        placement_models = []
        network_placements = {}  # network_id -> [(gx, gz)]
        if args.fixed_placements and os.path.exists(args.fixed_placements):
            with open(args.fixed_placements) as f:
                fixed_data = json.load(f)
            for spec in args.place:
                pc = PlacementConfig.parse(spec)
                spec_items = [d for d in fixed_data if d.get("spec") == spec]
                if not spec_items:
                    spec_items = [d for d in fixed_data if d.get("spec_index", -1) == args.place.index(spec)]
                for item in spec_items:
                    gx, gz = int(item["grid_x"]), int(item["grid_z"])
                    placements.append((gx, gz))
                    if not pc.no_road:
                        net = pc.road_network
                        if net not in network_placements:
                            network_placements[net] = []
                        network_placements[net].append((gx, gz))
                        road_placements.append((gx, gz))
                    placement_models.append((pc.source, gx, gz, item.get("scale", pc.scale), item.get("rotation", 0.0), spec,
                                             float(item.get("fr", 0)), item.get("fs", "circle")))
        else:
            for spec in args.place:
                pc = PlacementConfig.parse(spec)
                if pc.edge_margin == 0 and args.place_edge_margin > 0:
                    pc.edge_margin = args.place_edge_margin
                if pc.min_distance == 0 and args.place_min_dist > 0:
                    pc.min_distance = args.place_min_dist
                pts = feat_gen.place_objects(pc, zone_mask, zone_names,
                                             scale_x=scale_x, scale_z=scale_z,
                                             max_height=args.max_height,
                                             height_map=height_map,
                                             moisture_map=moisture_map,
                                             water_mask=water_mask)
                placements.extend(pts)
                if not pc.no_road:
                    net = pc.road_network
                    if net not in network_placements:
                        network_placements[net] = []
                    network_placements[net].extend(pts)
                    road_placements.extend(pts)
                for pt in pts:
                    placement_models.append((pc.source, int(pt[0]), int(pt[1]), pc.scale, 0.0, spec,
                                             pc.foundation_radius, pc.foundation_shape))

        # Generate roads per network
        combined_road_mask = np.zeros((h, w), dtype=float)
        road_layers = []  # (mask, color_rgb, paint, network_id, type_label)
        road_net_ids = sorted(network_placements.keys())
        print(f"  Road networks: {len(road_net_ids)}")
        for net in road_net_ids:
            pts = network_placements[net]
            if not pts:
                continue
            # Get road config for this network
            if net in road_specs:
                rns = road_specs[net]
                cfg = rns.to_road_config()
                paint = rns.paint
                color = rns.color
                print(f"    Network {net}: {cfg.label}, {len(pts)} placements, paint={paint}")
            else:
                rns = None
                cfg = default_road_cfg
                paint = args.road_paint
                color = cfg.color
                print(f"    Network {net}: {cfg.label} (default), {len(pts)} placements")
            net_mask, road_raw = feat_gen.generate_placed_roads(
                pts, height_map, cfg,
                world_w, world_h, args.max_height
            )
            # Mask out water cells if this network avoids water
            if rns and rns.no_water and water_mask is not None and water_mask.any():
                net_mask[water_mask] = 0.0
                print(f"      Avoiding water: masked {water_mask.sum()} cells")
            combined_road_mask = np.maximum(combined_road_mask, net_mask)
            road_layers.append((net_mask, color, paint, net, cfg.label))
            # Track first road mask/color for legacy code
            if road_mask is None:
                road_mask = net_mask
                road_color = color

        # If no network groups, fall back to flat road_placements
        if not road_net_ids and road_placements:
            print(f"  Network 0 (no grouping): {cfg.label}, {len(road_placements)} placements")
            road_mask, road_raw = feat_gen.generate_placed_roads(
                road_placements, height_map, default_road_cfg,
                world_w, world_h, args.max_height
            )
            road_color = default_road_cfg.color
            road_layers.append((road_mask, road_color, args.road_paint, 0, default_road_cfg.label))
            combined_road_mask = road_mask

        # Raise terrain under placements flagged with raise=1
        pad = 2
        for src, gx, gz, scale, rot, spec, *_ in placement_models:
            pc = PlacementConfig.parse(spec)
            if pc.raise_terrain and height_map[gz, gx] < params.sea_level:
                y0, y1 = max(0, gz - pad), min(h, gz + pad + 1)
                x0, x1 = max(0, gx - pad), min(w, gx + pad + 1)
                region = height_map[y0:y1, x0:x1]
                region[region < params.sea_level] = params.sea_level + 0.005

        # Flatten terrain under placed objects
        for gx, gz in placements:
            y0, y1 = max(0, gz - pad), min(h, gz + pad + 1)
            x0, x1 = max(0, gx - pad), min(w, gx + pad + 1)
            height_map[y0:y1, x0:x1] = height_map[gz, gx]

        # Apply shaped foundations for placements with foundation_radius > 0
        for _src, gx, gz, _scale, _rot, _spec, fr, fs in placement_models:
            if fr > 0:
                r = int(fr)
                y0 = max(0, gz - r); y1 = min(h, gz + r + 1)
                x0 = max(0, gx - r); x1 = min(w, gx + r + 1)
                cy, cx = gz, gx
                ys, xs = np.mgrid[y0:y1, x0:x1]
                dy = ys - cy
                dx = xs - cx
                if fs == "square":
                    mask = (np.abs(dy) <= r) & (np.abs(dx) <= r)
                elif fs == "oval":
                    mask = (dy / max(1, r * 0.5))**2 + (dx / max(1, r))**2 <= 1
                elif fs == "diamond":
                    mask = np.abs(dy) + np.abs(dx) <= r
                else:
                    mask = dx**2 + dy**2 <= r**2
                height_map[ys[mask], xs[mask]] = height_map[gz, gx]

        water_mask[height_map > params.sea_level] = False

        # Save height after pads but before road smoothing for edge blending
        terrain_with_pads = height_map.copy()

        # Smooth terrain under roads for a drivable surface
        road_region = combined_road_mask > 0.3
        if road_region.any():
            sigma = max(1.0, default_road_cfg.flatten_width * default_road_cfg.smoothness)
            if default_road_cfg.flatten_width > 1:
                flat = minimum_filter(height_map, size=default_road_cfg.flatten_width)
                height_map[road_region] = flat[road_region]
            smoothed = gaussian_filter(height_map, sigma=sigma)
            height_map[road_region] = smoothed[road_region]

            # Road edge blend — smooth transition between road and terrain
            if args.road_edge_blend > 0:
                dist_to_road = distance_transform_edt(~road_region)
                edge_zone = (dist_to_road <= args.road_edge_blend) & ~road_region
                if edge_zone.any():
                    weight = np.clip(
                        dist_to_road[edge_zone] / max(1, args.road_edge_blend), 0, 1
                    )
                    height_map[edge_zone] = (
                        terrain_with_pads[edge_zone] * weight
                        + smoothed[edge_zone] * (1 - weight)
                    )
                # Also blend inside road edges using gaussian on mask
                blend_sigma = max(0.3, args.road_edge_blend * 0.3)
                road_weight = gaussian_filter(
                    combined_road_mask.astype(float), sigma=blend_sigma
                ).clip(0, 1)
                height_map = (
                    terrain_with_pads * (1 - road_weight)
                    + height_map * road_weight
                )

        # Raise road terrain above sea level for networks with raise_terrain
        road_raise_needed = any(rns.raise_terrain for rns in road_specs.values())
        if road_raise_needed:
            road_cells = combined_road_mask > 0.3
            below_sea = height_map < params.sea_level
            raise_region = road_cells & below_sea
            if raise_region.any():
                height_map[raise_region] = params.sea_level + 0.005
                print(f"      Raised {raise_region.sum()} road cells above water")

        # Recompute water mask for cells that were raised above sea level
        water_mask[height_map > params.sea_level] = False

        # Keep road mask in feature_masks for analysis view
        feature_masks["placed_roads"] = combined_road_mask

        # Sort road layers by priority: lower network + type paint first (so highest is on top)
        type_priority = {"dirt": 0, "paved": 1, "highway": 2}
        road_layers.sort(key=lambda x: (x[3], type_priority.get(x[4], 0)))

        color_map = viz.generate_color_map(
            height_map, moisture_map, feature_masks, feat_gen.features,
            road_layers=[(m, c, p) for m, c, p, _n, _t in road_layers],
            placements=placements,
            water_mask=water_mask,
            swamp_mask=swamp_mask
    ).clip(0, 1)

        # Road hierarchy: higher types paint solidly over lower types underneath
        hw_mask = np.zeros(color_map.shape[:2], dtype=bool)
        hw_color = None
        pv_mask = np.zeros(color_map.shape[:2], dtype=bool)
        pv_color = None
        for rm, rc, rp, _n, t in road_layers:
            if rm is not None and rc is not None and rp > 0:
                m = rm > 0.3
                if t == "highway":
                    hw_mask |= m
                    hw_color = np.array(rc, dtype=np.float32)
                elif t == "paved":
                    pv_mask |= m
                    pv_color = np.array(rc, dtype=np.float32)
        if hw_mask.any() and hw_color is not None:
            color_map[hw_mask] = hw_color
        if pv_mask.any() and pv_color is not None:
            paved_excl = pv_mask & ~hw_mask
            if paved_excl.any():
                color_map[paved_excl] = pv_color

    if color_map is None:
        color_map = viz.generate_color_map(
            height_map, moisture_map, feature_masks, feat_gen.features,
            water_mask=water_mask,
            swamp_mask=swamp_mask
        ).clip(0, 1)

    print("Rendering 3D surface ...")
    viz.plot_3d(height_map, color_map, placements=placements)

    print("Rendering analysis views ...")
    viz.plot_analysis(height_map, moisture_map, color_map, feature_masks, placements=placements)

    if args.mesh:
        print("Exporting GLB mesh ...")
        extra_geometry = []
        if placement_models:
            model_cache = {}
            model_color = {"house": (0.82, 0.62, 0.39), "default": (0.7, 0.5, 0.3)}
            for model_path, gx, gz, model_scale, rotation, _spec, *_ in placement_models:
                if not os.path.exists(model_path):
                    print(f"  WARNING: model not found: {model_path}")
                    continue
                if model_path not in model_cache:
                    ext = os.path.splitext(model_path)[1].lower()
                    if ext == ".obj":
                        model_cache[model_path] = viz.load_obj_mesh(model_path)
                    elif ext == ".glb":
                        model_cache[model_path] = viz.load_glb_mesh(model_path)
                    else:
                        print(f"  WARNING: unsupported format: {model_path}")
                        continue
                mesh = model_cache[model_path]
                wx = gx / (w - 1) * world_w
                wz = gz / (h - 1) * world_h
                wy = height_map[gz, gx] * args.max_height
                pos = mesh["positions"].copy()
                if rotation:
                    angle = np.radians(rotation)
                    c, s = np.cos(angle), np.sin(angle)
                    R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
                    pos = pos @ R.T
                pos = pos * model_scale + np.array([wx, wy, wz])
                extra_geometry.append({
                    "positions": pos,
                    "uvs": mesh["uvs"].copy(),
                    "normals": mesh["normals"].copy(),
                    "indices": mesh["indices"].copy(),
                    "color": model_color.get("house", model_color["default"]),
                })
            if extra_geometry:
                print(f"  Merged {len(placement_models)} placed object(s) into mesh")
        viz.export_glb(height_map, color_map, filename="landscape.glb",
                       world_width=world_w, world_length=world_h, max_height=args.max_height,
                       thickness=args.thickness, solid=not args.layer,
                       extra_geometry=extra_geometry if extra_geometry else None)

    if args.export_obj:
        print("Exporting OBJ mesh ...")
        viz.export_obj(height_map, color_map, filename="landscape.obj",
                       world_width=world_w, world_length=world_h, max_height=args.max_height)

    if placements:
        placements_out = [
            {"x": float(x) / (w - 1) * world_w,
             "z": float(y) / (h - 1) * world_h,
             "y": float(height_map[y, x] * args.max_height),
             "grid_x": int(x), "grid_z": int(y)}
            for x, y in placements
        ]
        meta = {
            "world_width": world_w,
            "world_length": world_h,
            "max_height": args.max_height,
            "grid_size": [w, h],
            "placements": placements_out,
            "road": {"type": args.road_type, "max_steepness": args.max_steepness},
        }
        meta_path = viz._out("placement_data.json")
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)
        print(f"  Placement metadata: {meta_path}")

        # Per-placement data with rotation and spec tracking
        per_items = []
        for pi, (model_path, gx, gz, model_scale, rot, spec_str, *_) in enumerate(placement_models):
            per_items.append({
                "spec": spec_str,
                "spec_index": pi,
                "grid_x": gx, "grid_z": gz,
                "rotation": rot,
                "scale": model_scale,
                "world_x": float(gx) / (w - 1) * world_w,
                "world_z": float(gz) / (h - 1) * world_h,
                "world_y": float(height_map[gz, gx] * args.max_height),
            })
        per_path = viz._out("per_placements.json")
        with open(per_path, "w") as f:
            json.dump(per_items, f, indent=2)
        print(f"  Per-placement data: {per_path}")

    print("Done.")


print("Done.")


print("Done.")


def generate_terrain_for_export(
    size: tuple = (512, 512),
    seed: int = 42,
    roughness: float = None,
    season: str = "summer",
    sea_level: float = 0.35,
    water_level: float = 0.25,
    beach_level: float = 0.38,
    green_level: float = 0.55,
    mountain_level: float = 0.7,
    snow_level: float = 0.85,
    moisture_scale: float = 1.0,
    noise_octaves: int = 4,
    noise_persistence: float = 0.34,
    noise_lacunarity: float = 1.73,
    noise_frequency: float = 2.85,
    noise_jitter: float = 0.08,
    noise_sigma: float = 1.0,
    smoothness: float = 0.0,
    disable_features: bool = False,
    feature_intensity: float = 1.0,
    feature_height: float = 0.15,
    zone: str = None,
    zone_blend: float = 0.0,
    zone_edge_displacement: float = 0.0,
    domain_warping: float = 0.0,
    seed_off: bool = False,
    noise_randomize: bool = False,
    snow_elevation: float = 0.0,
    world_size: tuple = (500.0, 500.0),
    max_height: float = 25.0,
    thickness: float = 5.0,
    density: float = 0.1,
    base_radius: float = 0.5,
    peak: float = 0.0,
    peak_steepness: float = 1.0,
    peak_flatness: float = 0.0,
    peak_roundness: float = 0.0,
    base_shape: str = "circle",
    hill_count: int = 1,
    hill_amplitude: float = 1.0,
    params=None,
) -> tuple:
    """
    Generate height map and color map for terrain export.
    Returns (height_map, color_map, moisture_map, params).
    """
    import numpy as np
    from scipy.ndimage import gaussian_filter, distance_transform_edt

    from terrain.params import EnhancedTerrainParams, Season, ZoneLayout, ZoneSpec, PlacementConfig, RoadConfig, RoadNetworkSpec, RoadType, TerrainFeature
    from terrain.generator import TerrainGenerator
    from terrain.biomes import BiomeColorMapper
    from terrain.features import FeatureGenerator
    from terrain.visualization import TerrainVisualizer
    from scipy.ndimage import gaussian_filter, distance_transform_edt, label, binary_dilation
    import os

    # Create params - use provided params or create new ones
    if params is not None:
        params = params
    elif roughness is not None:
        params = EnhancedTerrainParams.from_roughness(roughness)
        params.season = Season(season)
        params.sea_level = sea_level
        params.mountain_level = mountain_level
        params.snow_level = snow_level
        params.moisture_scale = moisture_scale
        params.water_level = water_level
        params.beach_level = beach_level
        params.green_level = green_level
    else:
        params = EnhancedTerrainParams(
            size=(512, 512),
            season=Season(season),
            feature_density=density,
            sea_level=sea_level,
            water_level=water_level,
            beach_level=beach_level,
            green_level=green_level,
            mountain_level=mountain_level,
            snow_level=snow_level,
            moisture_scale=moisture_scale,
        )

    params.size = size
    params.octaves = noise_octaves
    params.persistence = noise_persistence
    params.lacunarity = noise_lacunarity
    params.base_frequency = noise_frequency
    params.noise_jitter = noise_jitter
    params.noise_sigma = noise_sigma

    gen = TerrainGenerator(params, seed=seed)
    biome_mapper = BiomeColorMapper(params)
    feat_gen = FeatureGenerator(params, gen)

    if roughness is not None:
        feat_gen.adjust_for_roughness(roughness / 100.0)

    if seed_off:
        noise_octaves = 0
        smoothness = 0
        noise_jitter = 0
        noise_sigma = 0

    # Generate base fractal noise
    height_map = gen.generate_fractal_noise()
    moisture_map = gen.generate_fractal_noise()

    # Seasonal effects
    height_map, moisture_map = feat_gen.apply_seasonal_effects(height_map, moisture_map)

    # Feature masks
    feature_masks = {}
    fi = feature_intensity
    fh = feature_height
    if not disable_features:
        for name, feature in feat_gen.features.items():
            feature_masks[name] = feat_gen.generate_feature_mask(feature)
            height_map += feature_masks[name] * feature.height_modifier * fi
            moisture_map += feature_masks[name] * feature.moisture_modifier * fi
        # Cap total feature contribution to fh fraction of BASE terrain range
        base_min = height_map.min()
        base_max = height_map.max()
        feat_contrib = sum(m * f.height_modifier * fi for m, f in zip(feature_masks.values(), feat_gen.features.values()))
        max_feat = feat_contrib.max()
        min_feat = feat_contrib.min()
        if max_feat - min_feat > (base_max - base_min) * fh:
            scale = (base_max - base_min) * fh / (max_feat - min_feat)
            height_map -= feat_contrib
            height_map += feat_contrib * scale

    height_map = (height_map - height_map.min()) / max(height_map.max() - height_map.min(), 1e-8)
    if smoothness > 0:
        height_map = gaussian_filter(height_map, sigma=smoothness)
    moisture_map = moisture_map * params.moisture_scale
    moisture_map = moisture_map.clip(0, 1)

    # Zone processing
    zone_mask = None
    zone_names = None
    water_mask = np.zeros_like(height_map, dtype=bool)
    swamp_mask = np.zeros_like(height_map, dtype=bool)
    no_valleys_zones = []
    h, w = height_map.shape
    world_w, world_h = world_size
    scale_x = world_w / (w - 1)
    scale_z = world_h / (h - 1)
    if zone is not None:
        zl = ZoneLayout.parse(zone)
        zone_mask = zl.generate_mask(params.size, seed=seed + 10000)
        zone_names = [z.name for z in zl.zones]
        water_mask = np.zeros_like(height_map, dtype=bool)
        swamp_mask = np.zeros_like(height_map, dtype=bool)
        extra_noise_map = None
        if any(z.noise_strength != 0 for z in zl.zones):
            extra_gen = TerrainGenerator(params, seed=seed + 9999)
            extra_noise_map = extra_gen.generate_fractal_noise()
            extra_noise_map = (extra_noise_map - 0.5) * 2
        for i, zone in enumerate(zl.zones):
            r = zone_mask == i
            if getattr(zone, 'no_valleys', False):
                no_valleys_zones.append((r.copy(), height_map[r].copy()))
            height_map[r] += zone.height_bias
            moisture_map[r] += zone.moisture_bias
            if zone.height_multiplier != 1.0:
                height_map[r] = height_map[r] * zone.height_multiplier
            if zone.steepness != 1.0 and (zone.steepness_always or (zone.steepness > 1.0 and zone.height_multiplier > 1.0)):
                mh = height_map[r].mean()
                height_map[r] = mh + (height_map[r] - mh) * zone.steepness
            if zone.roughness_noise > 0:
                cnt = r.sum()
                rng = np.random.default_rng(seed + i)
                height_map[r] += rng.normal(0, zone.roughness_noise, cnt)
            if zone.noise_strength != 0 and extra_noise_map is not None:
                zone_noise = extra_noise_map[r]
                if getattr(zone, 'zone_noise_sigma', 0) > 0:
                    ntmp = np.zeros_like(height_map)
                    ntmp[r] = zone_noise
                    ntmp = gaussian_filter(ntmp, sigma=zone.zone_noise_sigma)
                    zone_noise = ntmp[r]
                height_map[r] += zone.noise_strength * zone_noise
            if zone.fm_intensity != 0:
                fm = _generate_zone_feature_mask(r, zone, seed)
                height_map[r] += zone.fm_intensity * fm[r]
            if zone.flatten:
                height_map[r] = height_map[r].mean()
            if zone.crater_depth > 0:
                # crater logic simplified for export
                pass
            if zone.is_water:
                moisture_map[r] = 1.0
                if zone.lake_depth > 0:
                    # lake logic
                    pass
            # Zone peak/hill processing
            if zone.peak != 0 and zone.hill_count > 0:
                shapes = _parse_shape_weights(zone.shape_weights, zone.base_shape)
                hc = zone.hill_count
                zrng = np.random.default_rng(seed + i + 999)
                peak_amp = zone.peak / hc * zone.hill_amplitude

                def _apply_hill(hy, hx, pts_ys, pts_xs):
                    max_d = np.sqrt((pts_ys - hy)**2 + (pts_xs - hx)**2).max()
                    eff_r = max_d * max(0.01, zone.base_radius)
                    shape = zrng.choice(list(shapes.keys()), p=list(shapes.values()))
                    dist = _hill_shape_dist(pts_ys - hy, pts_xs - hx, shape, zrng)
                    inside = dist <= eff_r
                    if inside.any() and eff_r > 0:
                        norm_d = dist[inside] / eff_r
                        flatness = getattr(zone, 'peak_flatness', 0.0)
                        roundness = getattr(zone, 'peak_roundness', 0.0)
                        if flatness > 0:
                            flat_radius = flatness
                            if roundness > 0:
                                t = np.clip((norm_d - flat_radius) / (1.0 - flat_radius), 0, 1)
                                falloff = np.where(norm_d < flat_radius, 1.0, _rounded_falloff(t, roundness))
                            else:
                                safe_base = np.maximum(1.0 - (norm_d - flat_radius) / (1.0 - flat_radius), 1e-10)
                                falloff = np.where(norm_d < flat_radius, 1.0, safe_base ** zone.peak_steepness)
                        elif roundness > 0:
                            falloff = _rounded_falloff(norm_d, roundness)
                        else:
                            falloff = np.maximum(1.0 - norm_d, 1e-10) ** zone.peak_steepness
                        if getattr(zone, 'edge_max_steepness', 1.0) < 1.0:
                            threshold = zone.edge_max_steepness
                            t = np.clip((norm_d - threshold) / (1.0 - threshold + 1e-8), 0, 1)
                            edge_factor = 1.0 - t
                            falloff *= edge_factor
                        height_map[pts_ys[inside], pts_xs[inside]] += peak_amp * falloff

                if not zone.contiguous and zone.world_x is None:
                    from scipy.ndimage import label
                    labeled, n_features = label(r)
                    for comp_id in range(1, n_features + 1):
                        comp = labeled == comp_id
                        comp_ys, comp_xs = np.where(comp)
                        if len(comp_ys) < 4:
                            continue
                        comp_cy, comp_cx = comp_ys.mean(), comp_xs.mean()
                        _apply_hill(comp_cy, comp_cx, comp_ys, comp_xs)
                else:
                    ys, xs = np.where(r)
                    if zone.world_x is not None:
                        cy, cx = zone.world_z / scale_z, zone.world_x / scale_x
                    else:
                        cy, cx = ys.mean(), xs.mean()
                    _apply_hill(cy, cx, ys, xs)

    # Peak/hill processing
    if peak != 0 and hill_count > 0 and hill_amplitude > 0:
        shapes = _parse_shape_weights(None, base_shape)
        hc = hill_count
        zrng = np.random.default_rng(seed + 999)
        peak_amp = peak / hc * hill_amplitude

        def _apply_hill(hy, hx, pts_ys, pts_xs):
            max_d = np.sqrt((pts_ys - hy)**2 + (pts_xs - hx)**2).max()
            eff_r = max_d * max(0.01, base_radius)
            shape = zrng.choice(list(shapes.keys()), p=list(shapes.values()))
            dist = _hill_shape_dist(pts_ys - hy, pts_xs - hx, shape, zrng)
            inside = dist <= eff_r
            if inside.any() and eff_r > 0:
                norm_d = dist[inside] / eff_r
                flatness = peak_flatness
                roundness = peak_roundness
                if flatness > 0:
                    flat_radius = flatness
                    if roundness > 0:
                        t = np.clip((norm_d - flat_radius) / (1.0 - flat_radius), 0, 1)
                        falloff = np.where(norm_d < flat_radius, 1.0, _rounded_falloff(t, roundness))
                    else:
                        safe_base = np.maximum(1.0 - (norm_d - flat_radius) / (1.0 - flat_radius), 1e-10)
                        falloff = np.where(norm_d < flat_radius, 1.0, safe_base ** peak_steepness)
                elif roundness > 0:
                    falloff = _rounded_falloff(norm_d, roundness)
                else:
                    falloff = np.maximum(1.0 - norm_d, 1e-10) ** peak_steepness
                height_map[pts_ys[inside], pts_xs[inside]] += peak_amp * falloff

        h, w = height_map.shape
        ys, xs = np.indices((h, w))
        if hill_count == 1:
            cy, cx = h / 2, w / 2
            _apply_hill(cy, cx, ys, xs)
        else:
            zrng2 = np.random.default_rng(seed + 999)
            for _ in range(hill_count):
                idx = zrng2.integers(0, len(ys))
                hy, hx = int(ys[idx]), int(xs[idx])
                _apply_hill(cy, cx, ys, xs)

    # Post-zone renormalization
    _mn, _mx = height_map.min(), height_map.max()
    height_map = (height_map - _mn) / max(_mx - _mn, 1e-8)
    for r, base_h in no_valleys_zones:
        renorm_base = (base_h - _mn) / max(_mx - _mn, 1e-8)
        height_map[r] = np.maximum(height_map[r], renorm_base)

    # Create water mask and swamp mask for color generation
    water_mask = height_map < params.sea_level
    swamp_mask = np.zeros_like(height_map, dtype=bool)

    # Create feature masks for color generation
    feature_masks = {}
    if not disable_features:
        for name, feature in feat_gen.features.items():
            feature_masks[name] = feat_gen.generate_feature_mask(feature)

    # Generate color map with proper biome colors
    viz = TerrainVisualizer(params, BiomeColorMapper(params))
    color_map = viz.generate_color_map(
        height_map, moisture_map, feature_masks, feat_gen.features,
        water_mask=(height_map < params.sea_level),
        swamp_mask=swamp_mask
    )

    return height_map, color_map, moisture_map, params


def export_model_with_placements(
    model_path: str,
    out_path: str,
    placements: list,
    roads: list,
    world_width: float = 500.0,
    world_length: float = 500.0,
    max_height: float = 25.0,
    height_map: np.ndarray = None,
    color_map: np.ndarray = None,
    params: "EnhancedTerrainParams" = None,
) -> None:
    """
    Export a GLB/OBJ model with its placements and roads applied.
    If height_map and color_map are provided, includes the full terrain with elevation bands.
    """
    import io
    import json
    from terrain.visualization import TerrainVisualizer
    from terrain.biomes import BiomeColorMapper
    from terrain.params import EnhancedTerrainParams

    # Create visualizer with provided params or minimal params
    if params is None:
        params = EnhancedTerrainParams()
    biome_mapper = BiomeColorMapper(params)
    viz = TerrainVisualizer(params, biome_mapper)

    # Load the base model
    ext = os.path.splitext(model_path)[1].lower()
    if ext == ".obj":
        base_mesh = viz.load_obj_mesh(model_path)
    elif ext == ".glb":
        base_mesh = viz.load_glb_mesh(model_path)
    else:
        raise ValueError(f"Unsupported format: {ext}")

    # Prepare extra geometry list - only add base model if there are placements
    extra_geometry = []

    # Process model placements - each placement is a dict with model, x, z, rot, scale
    base_mesh_added = False
    for p in placements:
        if not isinstance(p, dict):
            continue
        model_ref = p.get("model", model_path)
        x = float(p.get("x", 0))
        z = float(p.get("z", 0))
        rot = float(p.get("rot", 0))
        scale = float(p.get("scale", 1.0))

        # Load the referenced model (or use base if same)
        base_name = os.path.basename(model_path)
        if model_ref == model_path or model_ref == base_name or model_ref == os.path.basename(model_path):
            mesh = base_mesh
        else:
            ext = os.path.splitext(model_ref)[1].lower()
            if ext == ".obj":
                mesh = viz.load_obj_mesh(model_ref)
            elif ext == ".glb":
                mesh = viz.load_glb_mesh(model_ref)
            else:
                print(f"  WARNING: Unsupported model format: {model_ref}")
                continue

        # Add base model at origin if this is the first placement referencing it
        if not base_mesh_added and model_ref == model_path:
            extra_geometry.append({
                "positions": base_mesh["positions"].astype(np.float32),
                "uvs": base_mesh.get("uvs", np.zeros((len(base_mesh["positions"]), 2), dtype=np.float32)).astype(np.float32),
                "normals": base_mesh.get("normals", np.zeros((len(base_mesh["positions"]), 3), dtype=np.float32)).astype(np.float32),
                "indices": base_mesh["indices"].astype(np.uint32),
                "textured": True,
            })
            base_mesh_added = True

        # Apply transform: scale -> rotate -> translate
        pos = mesh["positions"].astype(np.float32).copy()
        if scale != 1.0:
            pos *= scale
        if rot != 0.0:
            angle = np.radians(rot)
            c, s = np.cos(angle), np.sin(angle)
            R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32)
            pos = pos @ R.T
        # Translate: x,z are in world units; convert from grid if needed
        # Assume x,z are in world units (0 to world_width/length)
        pos += np.array([x, 0, z], dtype=np.float32)

        extra_geometry.append({
            "positions": pos,
            "uvs": mesh.get("uvs", np.zeros((len(mesh["positions"]), 2), dtype=np.float32)).astype(np.float32),
            "normals": mesh.get("normals", np.zeros((len(mesh["positions"]), 3), dtype=np.float32)).astype(np.float32),
            "indices": mesh["indices"].astype(np.uint32),
            "textured": True,
        })

    # Use provided height_map/color_map or create minimal flat ones
    if height_map is not None and color_map is not None:
        height_map = height_map.astype(np.float32)
        color_map = color_map.astype(np.float32)
    else:
        # Create minimal flat height map and color map
        height_map = np.zeros((2, 2), dtype=np.float32)
        color_map = np.ones((2, 2, 3), dtype=np.float32) * 0.5

    # Export
    out_ext = os.path.splitext(out_path)[1].lower()
    if out_ext == ".obj":
        viz.export_obj(
            height_map,
            color_map,
            filename=out_path,
            world_width=world_width,
            world_length=world_length,
            max_height=max_height
        )
    else:
        viz.export_glb(
            height_map,
            color_map,
            filename=out_path,
            world_width=world_width,
            world_length=world_length,
            max_height=max_height,
            thickness=5.0,  # match main Generate default
            solid=True,     # match main Generate (solid base)
            extra_geometry=extra_geometry
        )


if __name__ == "__main__":
    main()
