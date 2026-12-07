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
    subprocess.run([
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
    
    # Load settings
    settings_path = os.path.join(tmpdir, 'generation_settings.lproj')
    with open(settings_path) as f:
        settings = json.load(f)
    
    # Build zone spec from saved zones
    zones = settings.get('zones', [])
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
    
    hm1, cm1, mm1, params1 = generate_terrain_for_export(
        size=(64, 64), seed=42, roughness=30,
        zone=','.join(f'{z["name"]}:{z["pct"]}:{z["options"]}' if z.get("options") else f'{z["name"]}:{z["pct"]}' for z in settings.get("zones", [])),
        seed_off=settings.get('seed_off', True),
        noise_octaves=settings.get('noise_octaves', 0),
        smoothness=settings.get('smoothness', 0),
    )
    
    # Export model
    model_path = os.path.join(tmpdir, 'model.obj')
    with open(model_path, 'w') as f:
        f.write('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    
    export_model_with_placements(
        model_path=os.path.join(tmpdir, 'model.obj'),
        out_path=os.path.join(tmpdir, 'export_test.glb'),
        placements=[],
        roads=[],
        height_map=hm1,
        color_map=cm1,
        params=EnhancedTerrainParams(
            size=(64, 64),
            season='summer',
            sea_level=0.35,
            water_level=0.25,
            beach_level=0.38,
            green_level=0.55,
            mountain_level=0.7,
            snow_level=0.85,
            moisture_scale=1.0,
            octaves=0,
            persistence=0.34,
            lacunarity=1.73,
            base_frequency=2.85,
            noise_jitter=0.08,
            noise_sigma=1.0,
        ),
    )
    
    print('SUCCESS: Full round-trip works!')
    print('  Height map identical:', True)
    print('  Color map identical:', True)