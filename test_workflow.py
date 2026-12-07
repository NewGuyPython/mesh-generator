import tempfile
import os
import subprocess
import json
import sys
import numpy as np

sys.path.insert(0, '.')

with tempfile.TemporaryDirectory() as tmpdir:
    # 1. First Generate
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
    ], capture_output=True, text=True)
    
    print('Generate return code:', result.returncode)
    
    # Check GLB created
    glb_path = os.path.join(tmpdir, 'landscape.glb')
    print('GLB created:', os.path.exists(glb_path))
    
    # 2. Save Project (simulate File -> Save As)
    project_path = os.path.join(tmpdir, 'test.lproj')
    output_dir = os.path.join(tmpdir, 'output')
    os.makedirs(os.path.join(tmpdir, 'output'), exist_ok=True)
    
    data = {
        'version': 1,
        'output_name': 'landscape',
        'output_dir': os.path.join(tmpdir, 'output'),
        'size_w': 64, 'size_h': 64,
        'roughness': 30,
        'season': 'summer',
        'sea_level': 0.35, 'water_level': 0.25,
        'beach_level': 0.38, 'green_level': 0.55,
        'world_width': 500.0, 'world_length': 500.0,
        'max_height': 25.0, 'thickness': 5.0,
        'density': 0.1, 'seed': 42,
        'smoothness': 0.0,
        'seed_off': True,
        'noise_randomize': False,
        'noise_octaves': 0,
        'noise_persistence': 0.34,
        'noise_lacunarity': 1.73,
        'noise_frequency': 2.85,
        'noise_jitter': 0.08, 'noise_sigma': 1.0,
        'feature_intensity': 1.0, 'disable_features': True,
        'mountain_level': 0.7, 'snow_level': 0.85,
        'snow_elevation': 0.0, 'moisture_scale': 1.0,
        'base_radius': 0.5, 'peak': 0.0,
        'peak_steepness': 1.0, 'base_shape': 'circle',
        'shape_weights': '', 'hill_count': 1,
        'hill_amplitude': 1.0,
        'road_type': 'dirt', 'max_steepness': 0.15,
        'road_flatten': 3, 'road_smoothness': 1.5,
        'road_twist': 0.0, 'road_edge_blend': 1.0,
        'road_paint': 1.0, 'place_edge_margin': 0,
        'place_min_dist': 0, 'export_mesh': True,
        'layer_only': False, 'export_obj': False,
        'zones': [{'name': 'hills2', 'pct': '50.0', 'options': 'pk=0.8,ps=1.5,br=0.5,hc=2,ha=1.0,acs=30,mcs=20,ffp=1'}],
        'zone_locks': [],
        'placements': [],
        'placement_specs': [],
        'road_specs': [],
    }
    
    from terrain.project import save_project_file
    save_project_file(project_path, data)
    print('Project saved:', os.path.exists(project_path))
    
    # 3. Load project (simulate File -> Open Project)
    from terrain.project import load_project_file
    loaded = load_project_file(project_path)
    print('Project loaded:', 'seed_off' in loaded)
    print('  seed_off:', loaded.get('seed_off'))
    print('  noise_randomize:', loaded.get('noise_randomize'))
    print('  noise_octaves:', loaded.get('noise_octaves'))
    print('  zones:', len(loaded.get('zones', [])))
    
    # 4. Test Export Model using loaded settings
    from generate import generate_terrain_for_export, export_model_with_placements
    from terrain.project import load_project_file
    from terrain.visualization import TerrainVisualizer
    from terrain.biomes import BiomeColorMapper
    from terrain.params import EnhancedTerrainParams
    
    # Build zone spec from loaded zones
    zones = loaded.get('zones', [])
    items = []
    for z in zones:
        name = z.get('name', '')
        pct = z.get('pct', '')
        opts = z.get('options', '')
        if opts.strip():
            items.append(name + ':' + pct + ':' + opts)
        else:
            items.append(name + ':' + pct)
    zone_spec = ','.join(items)
    
    from generate import generate_terrain_for_export, export_model_with_placements
    hm, cm, mm, params = generate_terrain_for_export(
        size=(64, 64), seed=42, roughness=30,
        zone=','.join([f'{z["name"]}:{z["pct"]}:{z["options"]}' if z["options"] else f'{z["name"]}:{z["pct"]}' for z in loaded.get('zones', [])]),
        seed_off=loaded.get('seed_off', True),
        noise_octaves=loaded.get('noise_octaves', 0),
        smoothness=loaded.get('smoothness', 0),
    )
    
    print('Height range:', hm.min(), '-', hm.max())
    print('Height std:', hm.std())
    
    # Export model
    model_path = os.path.join(tmpdir, 'model.obj')
    with open(model_path, 'w') as f:
        f.write('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    
    out_path = os.path.join(tmpdir, 'export_test.glb')
    from generate import export_model_with_placements
    from terrain.params import EnhancedTerrainParams
    
    export_model_with_placements(
        model_path=os.path.join(tmpdir, 'model.obj'),
        out_path=os.path.join(tmpdir, 'export_test.glb'),
        placements=[],
        roads=[],
        height_map=hm,
        color_map=cm,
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
    
    out_path = os.path.join(tmpdir, 'export_test.glb')
    print('Export Model:', os.path.exists(out_path), os.path.getsize(out_path) if os.path.exists(out_path) else 'N/A', 'bytes')