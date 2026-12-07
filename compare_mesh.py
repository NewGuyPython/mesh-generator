import tempfile
import os
import subprocess
import json
import numpy as np

# Test main Generate
with tempfile.TemporaryDirectory() as tmpdir:
    subprocess.run([
        'python', 'generate.py',
        '--output', tmpdir,
        '--size', '128', '128',
        '--roughness', '30',
        '--zone', 'hills2:50:pk=0.8,ps=1.5,br=0.5,hc=2,ha=1.0,acs=30,mcs=20,ffp=1',
        '--noise-octaves', '0',
        '--smoothness', '0',
        '--mesh',
    ], capture_output=True)
    
    glb = os.path.join(tmpdir, 'landscape.glb')
    with open(glb, 'rb') as f:
        data = f.read()
    
    json_len = int.from_bytes(data[12:16], 'little')
    json_data = data[20:20+json_len]
    doc = json.loads(json_data)
    
    meshes = doc.get('meshes', [])
    prim = meshes[0]['primitives'][0]
    attrs = prim['attributes']
    
    pos_acc = doc['accessors'][attrs['POSITION']]
    print('MAIN GENERATE:')
    print('  Vertices:', pos_acc['count'])
    print('  Min:', pos_acc['min'])
    print('  Max:', pos_acc['max'])
    
    bv_idx = pos_acc['bufferView']
    bv = doc['bufferViews'][bv_idx]
    offset = bv['byteOffset']
    length = bv['byteLength']
    bin_data = data[20+json_len+8+offset:20+json_len+8+offset+length]
    positions = np.frombuffer(bin_data, dtype=np.float32).reshape(-1, 3)
    print('  Position range: X={:.1f}-{:.1f}, Y={:.1f}-{:.1f}, Z={:.1f}-{:.1f}'.format(
        positions[:,0].min(), positions[:,0].max(),
        positions[:,1].min(), positions[:,1].max(),
        positions[:,2].min(), positions[:,2].max()))

# Test Export Model
from generate import generate_terrain_for_export, export_model_with_placements
hm, cm, mm, params = generate_terrain_for_export(
    size=(128, 128), seed=42, roughness=30,
    mountain_level=0.7, snow_level=0.85, beach_level=0.38, green_level=0.55,
    zone='hills2:50:pk=0.8,ps=1.5,br=0.5,hc=2,ha=1.0,acs=30,mcs=20,ffp=1',
    seed_off=True,
)

with tempfile.NamedTemporaryFile(suffix='.obj', delete=False) as f:
    f.write(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    model_path = f.name
with tempfile.NamedTemporaryFile(suffix='.glb', delete=False) as f:
    out_path = f.name

try:
    export_model_with_placements(
        model_path=model_path,
        out_path=out_path,
        placements=[],
        roads=[],
        world_width=500.0,
        world_length=500.0,
        max_height=25.0,
        height_map=hm,
        color_map=cm,
        params=params,
    )
    
    with open(out_path, 'rb') as f:
        data = f.read()
    
    json_len = int.from_bytes(data[12:16], 'little')
    json_data = data[20:20+json_len]
    doc = json.loads(json_data)
    
    meshes = doc.get('meshes', [])
    prim = meshes[0]['primitives'][0]
    attrs = prim['attributes']
    
    pos_acc = doc['accessors'][attrs['POSITION']]
    print('EXPORT MODEL:')
    print('  Vertices:', pos_acc['count'])
    print('  Min:', pos_acc['min'])
    print('  Max:', pos_acc['max'])
    
    bv_idx = pos_acc['bufferView']
    bv = doc['bufferViews'][bv_idx]
    offset = bv['byteOffset']
    length = bv['byteLength']
    bin_data = data[20+json_len+8+offset:20+json_len+8+offset+length]
    positions = np.frombuffer(bin_data, dtype=np.float32).reshape(-1, 3)
    print('  Position range: X={:.1f}-{:.1f}, Y={:.1f}-{:.1f}, Z={:.1f}-{:.1f}'.format(
        positions[:,0].min(), positions[:,0].max(),
        positions[:,1].min(), positions[:,1].max(),
        positions[:,2].min(), positions[:,2].max()))

finally:
    os.unlink(model_path)
    os.unlink(out_path)