import sys
sys.path.insert(0, r'C:\Users\treve\Data_Archive\Code_Landia\Python_code\generators\landscape\landscape_editor')
from generate import export_model_with_placements

export_model_with_placements(
    model_path=r'C:\Users\treve\Data_Archive\Code_Landia\Python_code\generators\landscape\landscape_editor\house.obj',
    out_path='ai_test.glb',
    placements=[{'model': r'C:\Users\treve\Data_Archive\Code_Landia\Python_code\generators\landscape\landscape_editor\house.obj', 'x': 0, 'z': 0, 'rot': 0, 'scale': 1.0} for _ in range(5)],
    roads=[{'network': 0, 'type': 'dirt', 'steep': 0, 'width': 3, 'flatten': 3, 'smooth': 1.5, 'twist': 0.0, 'paint': 1.0, 'noW': False, 'raise': False}],
    world_width=500,
    world_length=500,
    max_height=25
)
print('Export complete')