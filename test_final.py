import tempfile
import os
import subprocess
import json
import numpy as np
from generate import generate_terrain_for_export, export_model_with_placements
from terrain.project import load_project_file
from terrain.params import EnhancedTerrainParams

with tempfile.TemporaryDirectory() as tmpdir:
    # 1. Generate
    result = subprocess.run([
        'python', 'generate.py',
        '--output', tmpdir,
        '--size', '64', '64',
        '--roughness', '30',
        '--zone', 'hills2:50:pk=0.8,ps=1.5,br=0.5,hc=2,ha=1.0,acs=30,mcs=20,ffp=1',
        '--noise-octaves', '0',
        '--smoothness', '0',
        '--seed-off',
        '--mesh',
    ], capture_output=True)
    
    print('Generate:', 'PASS' if result.returncode == 0 else 'FAIL')
    
    # Load settings
    settings_path = os.path.join(tmpdir, 'generation_settings.lproj')
    with open(settings_path) as f:
        saved = json.load(f)
    
    # Build zone spec from saved zones
    zones = saved.get('zones', [])
    items = []
    for z in zones:
        name = z.get('name', '')
        pct = z.get('pct', '')
        opts = z.get('options', '')
        if opts.strip():
            items.append(f'{name}:{pct}:{opts}')
        else:
            items.append(f'{name}:{pct}')
    zone_spec = ','.join(items)
    
    # Generate terrain using saved settings
    from generate import generate_terrain_for_export, export_model_with_placements
    from terrain.params import EnhancedTerrainParams
    
    hm, cm, mm, params = generate_terrain_for_export(
        size=(saved.get('size_w', 64), saved.get('size_h', 64)),
        seed=saved.get('seed', 42),
        roughness=saved.get('roughness', 30),
        zone=zone_spec,
        seed_off=saved.get('seed_off', True),
        noise_octaves=saved.get('noise_octaves', 0),
        smoothness=saved.get('smoothness', 0),
        mountain_level=saved.get('mountain_level', 0.7),
        snow_level=saved.get('snow_level', 0.85),
        beach_level=saved.get('beach_level', 0.38),
        green_level=saved.get('green_level', 0.55),
        sea_level=saved.get('sea_level', 0.35),
        moisture_scale=saved.get('moisture_scale', 1.0),
        noise_octaves=saved.get('noise_octaves', 0),
        noise_persistence=saved.get('noise_persistence', 0.34),
        noise_lacunarity=saved.get('noise_lacunarity', 1.73),
        noise_frequency=saved.get('noise_frequency', 2.85),
        noise_jitter=saved.get('noise_jitter', 0.08),
        noise_sigma=saved.get('noise_sigma', 1.0),
        mountain_level=saved.get('mountain_level', 0.7),
        snow_level=saved.get('snow_level', 0.85),
        beach_level=saved.get('beach_level', 0.38),
        green_level=saved.get('green_level', 0.55),
        sea_level=saved.get('sea_level', 0.35),
        moisture_scale=saved.get('moisture_scale', 1.0),
        noise_octaves=saved.get('noise_octaves', 0),
        noise_persistence=saved.get('noise_persistence', 0.34),
        noise_lacunarity=saved.get('noise_lacunarity', 1.73),
        noise_frequency=saved.get('noise_frequency', 2.85),
        noise_jitter=saved.get('noise_jitter', 0.08),
        noise_sigma=saved.get('noise_sigma', 1.0),
        disable_features=saved.get('disable_features', False),
        feature_intensity=saved.get('feature_intensity', 1.0),
        feature_height=saved.get('feature_height', 0.15),
    )
    
    print('Terrain generated:')
    print(f'  Height range: {hm.min():.3f}-{hm.max():.3f}')
    print(f'  Height std: {hm.std():.3f}')
    unique = len(np.unique(np.round(cm, 3).reshape(-1, 3), axis=0))
    print(f'  Biome colors: {unique}')
    
    # Export model
    with tempfile.NamedTemporaryFile(suffix='.obj', delete=False) as f:
        f.write(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
        model_path = f.name
    
    with tempfile.NamedTemporaryFile(suffix='.glb', delete=False) as f:
        out_path = f.name
    
    export_model_with_placements(
        model_path=model_path,
        out_path=out_path,
        placements=[],
        roads=[],
        height_map=hm,
        color_map=cm,
        params=EnhancedTerrainParams(
            size=(saved.get('size_w', 64), saved.get('size_h', 64)),
            season=saved.get('season', 'summer'),
            sea_level=saved.get('sea_level', 0.35),
            water_level=saved.get('water_level', 0.25),
            beach_level=saved.get('beach_level', 0.38),
            green_level=saved.get('green_level', 0.55),
            mountain_level=saved.get('mountain_level', 0.7),
            snow_level=saved.get('snow_level', 0.85),
            moisture_scale=saved.get('moisture_scale', 1.0),
            octaves=saved.get('noise_octaves', 0) if saved.get('noise_octaves', 0) > 0 else 0,
            persistence=saved.get('noise_persistence', 0.34),
            lacunarity=saved.get('noise_lacunarity', 1.73),
            base_frequency=saved.get('noise_frequency', 2.85),
            noise_jitter=saved.get('noise_jitter', 0.08),
            noise_sigma=saved.get('noise_sigma', 1.0),
        ),
    )
    print('Export successful!')
    print(f'  Output size: {os.path.getsize(out_path)} bytes')
    
    os.unlink(model_path)
    os.unlink(out_path)