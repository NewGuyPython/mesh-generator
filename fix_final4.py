import re

with open('gui.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add preserve_zones variable after seed_off
content = content.replace(
    'self.seed_off = tk.BooleanVar(value=True)\n        self.random_seed = tk.BooleanVar(value=False)',
    'self.seed_off = tk.BooleanVar(value=True)\n        self.preserve_zones = tk.BooleanVar(value=False)\n        self.random_seed = tk.BooleanVar(value=False)'
)

# 2. Add checkbox after Export Model button
content = content.replace(
    'ttk.Button(btnf, text="Export Model\u2026", command=self._export_model).pack(side="left", padx=2)\n\n        self.place_status',
    'ttk.Button(btnf, text="Export Model\u2026", command=self._export_model).pack(side="left", padx=2)\n        ttk.Checkbutton(btnf, text="Preserve Zones", variable=self.preserve_zones).pack(side="left", padx=6)\n\n        self.place_status'
)

# 3. Update _project_data to include seed_off, noise_randomize, noise_octaves
content = content.replace(
    '"seed": self.seed.get(),\n            "smoothness": self.smoothness.get(),\n            "mountain_level": self.mountain_level.get()',
    '"seed": self.seed.get(),\n            "smoothness": self.smoothness.get(),\n            "seed_off": self.seed_off.get(),\n            "noise_randomize": self.noise_randomize.get(),\n            "noise_octaves": self.noise_octaves.get(),\n            "mountain_level": self.mountain_level.get()'
)

# 4. Replace the _export_model method
old_export = '''    def _export_model(self):
        if not hasattr(self, "_loaded_model_path") or not self._loaded_model_path:
            messagebox.showwarning("No Model", "Import a model first.")
            return
        out = filedialog.asksaveasfilename(
            title="Export Model (GLB/OBJ)",
            defaultextension=".glb",
            filetypes=[("GLB files", "*.glb"), ("OBJ files", "*.obj")]
        )
        if not out:
            return
        self._log(f"Exporting model to {out}...")
        try:
            from generate import export_model_with_placements

            # Extract placements from the regular Placements tab tree
            # Only use model-editor format entries (explicit x,z coordinates)
            # Regular format (13 values): model, count, target, exclude, minh, maxh, mind, maxd, edge, scale, bands, no_road, road_network
            # Model editor format (8 values): model, x, z, rot, scale, bands, no_road, network
            placements = []
            for item in self.place_tree.get_children():
                vals = self.place_tree.item(item, "values")
                if len(vals) == 8:
                    # Model editor format: model, x, z, rot, scale, bands, no_road, network
                    try:
                        x = float(vals[1]) if vals[1] else 0.0
                        z = float(vals[2]) if vals[2] else 0.0
                        rot = float(vals[3]) if vals[3] else 0.0
                        scale = float(vals[4]) if vals[4] else 1.0
                    except ValueError:
                        continue  # Skip invalid entries
                    placements.append({
                        "model": vals[0],
                        "x": x,
                        "z": z,
                        "rot": rot,
                        "scale": scale,
                    })
                # Skip regular placement format (no explicit coordinates)
            
            # Extract roads from the regular Roads tab tree
            roads = []
            for item in self.road_tree.get_children():
                vals = self.road_tree.item(item, "values")
                if len(vals) >= 10:
                    try:
                        roads.append({
                            "network": vals[0],
                            "type": vals[1],
                            "steep": float(vals[2]) if vals[2] else 0.0,
                            "width": float(vals[3]) if vals[3] else 0.0,
                            "flatten": float(vals[4]) if vals[4] else 0.0,
                            "smooth": float(vals[5]) if vals[5] else 0.0,
                            "twist": float(vals[6]) if vals[6] else 0.0,
                            "paint": float(vals[7]) if vals[7] else 1.0,
                            "noW": vals[8] == "1",
                            "raise": vals[9] == "1",
                        })
                    except ValueError:
                        continue  # Skip invalid entries
            
            from generate import export_model_with_placements, generate_terrain_for_export
            height_map, color_map, _, _ = generate_terrain_for_export(
                size=(self.size_w.get(), self.size_h.get()),
                seed=self.seed.get(),
                roughness=self.roughness.get(),
                season=self.season.get(),
                sea_level=self.sea_level.get(),
                water_level=self.water_level.get(),
                beach_level=self.beach_level.get(),
                green_level=self.green_level.get(),
                mountain_level=self.mountain_level.get(),
                snow_level=self.snow_level.get(),
                moisture_scale=self.moisture_scale.get(),
                noise_octaves=self.noise_octaves.get(),
                noise_persistence=self.noise_persistence.get(),
                noise_lacunarity=self.noise_lacunarity.get(),
                noise_frequency=self.noise_base_freq.get(),
                noise_jitter=self.noise_jitter.get(),
                noise_sigma=self.noise_sigma.get(),
                smoothness=self.smoothness.get(),
                disable_features=self.disable_features.get(),
                feature_intensity=self.feature_intensity.get(),
                feature_height=self.feature_height.get(),
                zone=self._zone_spec(),
                zone_blend=self.zone_blend_radius.get(),
                zone_edge_displacement=self.zone_edge_displacement.get(),
                domain_warping=self.domain_warping.get(),
                seed_off=self.seed_off.get(),
                noise_randomize=self.noise_randomize.get(),
                snow_elevation=self.snow_elevation.get(),
                world_size=(self.world_width.get(), self.world_length.get()),
                max_height=self.max_height.get(),
                thickness=self.thickness.get(),
                density=self.density.get(),
                base_radius=self.base_radius.get(),
                peak=self.peak.get(),
                peak_steepness=self.peak_steepness.get(),
                peak_flatness=self.peak_flatness.get(),
                peak_roundness=self.peak_roundness.get(),
                base_shape=self.base_shape.get(),
                hill_count=self.hill_count.get(),
                hill_amplitude=self.hill_amplitude.get(),
            )
            # Create params object for export with biome colors
            export_params = EnhancedTerrainParams(
                size=(self.size_w.get(), self.size_h.get()),
                season=self.season.get(),
                sea_level=self.sea_level.get(),
                water_level=self.water_level.get(),
                beach_level=self.beach_level.get(),
                green_level=self.green_level.get(),
                mountain_level=self.mountain_level.get(),
                snow_level=self.snow_level.get(),
                moisture_scale=self.moisture_scale.get(),
                octaves=self.noise_octaves.get() if self.noise_octaves.get() > 0 else 0,
                persistence=self.noise_persistence.get(),
                lacunarity=self.noise_lacunarity.get(),
                base_frequency=self.noise_base_freq.get(),
                noise_jitter=self.noise_jitter.get(),
                noise_sigma=self.noise_sigma.get(),
            )
            export_model_with_placements(
                model_path=self._loaded_model_path,
                out_path=out,
                placements=placements,
                roads=roads,
                height_map=height_map,
                color_map=color_map,
                params=export_params,
            )
            self._log(f"Export complete: {out}")
            messagebox.showinfo("Export Complete", f"Model exported to {out}")
        except Exception as e:
            self._log(f"Export failed: {e}")
            messagebox.showerror("Export Failed", str(e))'''

new_export = '''    def _export_model(self):
        if not hasattr(self, "_loaded_model_path") or not self._loaded_model_path:
            messagebox.showwarning("No Model", "Import a model first.")
            return
        out = filedialog.asksaveasfilename(
            title="Export Model (GLB/OBJ)",
            defaultextension=".glb",
            filetypes=[("GLB files", "*.glb"), ("OBJ files", "*.obj")]
        )
        if not out:
            return
        self._log(f"Exporting model to {out}...")
        try:
            from generate import export_model_with_placements, generate_terrain_for_export
            from terrain.project import load_project_file
            import os
            
            # Extract placements from the regular Placements tab tree
            # Only use model-editor format entries (explicit x,z coordinates)
            # Regular format (13 values): model, count, target, exclude, minh, maxh, mind, maxd, edge, scale, bands, no_road, road_network
            # Model editor format (8 values): model, x, z, rot, scale, bands, no_road, network
            placements = []
            for item in self.place_tree.get_children():
                vals = self.place_tree.item(item, "values")
                if len(vals) == 8:
                    # Model editor format: model, x, z, rot, scale, bands, no_road, network
                    try:
                        x = float(vals[1]) if vals[1] else 0.0
                        z = float(vals[2]) if vals[2] else 0.0
                        rot = float(vals[3]) if vals[3] else 0.0
                        scale = float(vals[4]) if vals[4] else 1.0
                    except ValueError:
                        continue
                    placements.append({
                        "model": vals[0],
                        "x": x,
                        "z": z,
                        "rot": rot,
                        "scale": scale,
                    })
                # Skip regular placement format (no explicit coordinates)
            
            # Extract roads from the regular Roads tab tree
            roads = []
            for item in self.road_tree.get_children():
                vals = self.road_tree.item(item, "values")
                if len(vals) >= 10:
                    try:
                        roads.append({
                            "network": vals[0],
                            "type": vals[1],
                            "steep": float(vals[2]) if vals[2] else 0.0,
                            "width": float(vals[3]) if vals[3] else 0.0,
                            "flatten": float(vals[4]) if vals[4] else 0.0,
                            "smooth": float(vals[5]) if vals[5] else 0.0,
                            "twist": float(vals[6]) if vals[6] else 0.0,
                            "paint": float(vals[7]) if vals[7] else 1.0,
                            "noW": vals[8] == "1",
                            "raise": vals[9] == "1",
                        })
                    except ValueError:
                        continue  # Skip invalid entries
            
            # If Preserve Zones is checked, load saved generation settings
            if self.preserve_zones.get():
                out_dir = os.path.dirname(out) or os.getcwd()
                settings_path = os.path.join(out_dir, "generation_settings.lproj")
                if os.path.exists(settings_path):
                    self._log(f"Preserving zones from {settings_path}")
                    saved = load_project_file(settings_path)
                    # Use saved settings for terrain generation
                    height_map, color_map, _, _ = generate_terrain_for_export(
                        size=(saved.get("size_w", self.size_w.get()), saved.get("size_h", self.size_h.get())),
                        seed=saved.get("seed", self.seed.get()),
                        roughness=saved.get("roughness", self.roughness.get()),
                        season=saved.get("season", self.season.get()),
                        sea_level=saved.get("sea_level", self.sea_level.get()),
                        water_level=saved.get("water_level", self.water_level.get()),
                        beach_level=saved.get("beach_level", self.beach_level.get()),
                        green_level=saved.get("green_level", self.green_level.get()),
                        mountain_level=saved.get("mountain_level", self.mountain_level.get()),
                        snow_level=saved.get("snow_level", self.snow_level.get()),
                        moisture_scale=saved.get("moisture_scale", self.moisture_scale.get()),
                        noise_octaves=saved.get("noise_octaves", self.noise_octaves.get()),
                        noise_persistence=saved.get("noise_persistence", self.noise_persistence.get()),
                        noise_lacunarity=saved.get("noise_lacunarity", self.noise_lacunarity.get()),
                        noise_frequency=saved.get("noise_frequency", self.noise_base_freq.get()),
                        noise_jitter=saved.get("noise_jitter", self.noise_jitter.get()),
                        noise_sigma=saved.get("noise_sigma", self.noise_sigma.get()),
                        smoothness=saved.get("smoothness", self.smoothness.get()),
                        disable_features=saved.get("disable_features", self.disable_features.get()),
                        feature_intensity=saved.get("feature_intensity", self.feature_intensity.get()),
                        feature_height=saved.get("feature_height", self.feature_height.get()),
                        zone=saved.get("zone", self._zone_spec()),
                        zone_blend=saved.get("zone_blend", self.zone_blend_radius.get()),
                        zone_edge_displacement=saved.get("zone_edge_displacement", self.zone_edge_displacement.get()),
                        domain_warping=saved.get("domain_warping", self.domain_warping.get()),
                        seed_off=saved.get("seed_off", self.seed_off.get()),
                        noise_randomize=saved.get("noise_randomize", self.noise_randomize.get()),
                        snow_elevation=saved.get("snow_elevation", self.snow_elevation.get()),
                        world_size=(saved.get("world_width", self.world_width.get()), saved.get("world_length", self.world_length.get())),
                        max_height=saved.get("max_height", self.max_height.get()),
                        thickness=saved.get("thickness", self.thickness.get()),
                        density=saved.get("density", self.density.get()),
                        base_radius=saved.get("base_radius", self.base_radius.get()),
                        peak=saved.get("peak", self.peak.get()),
                        peak_steepness=saved.get("peak_steepness", self.peak_steepness.get()),
                        peak_flatness=saved.get("peak_flatness", self.peak_flatness.get()),
                        peak_roundness=saved.get("peak_roundness", self.peak_roundness.get()),
                        base_shape=saved.get("base_shape", self.base_shape.get()),
                        hill_count=saved.get("hill_count", self.hill_count.get()),
                        hill_amplitude=saved.get("hill_amplitude", self.hill_amplitude.get()),
                    )
                    # Create params object for export with biome colors
                    export_params = EnhancedTerrainParams(
                        size=(saved.get("size_w", self.size_w.get()), saved.get("size_h", self.size_h.get())),
                        season=saved.get("season", self.season.get()),
                        sea_level=saved.get("sea_level", self.sea_level.get()),
                        water_level=saved.get("water_level", self.water_level.get()),
                        beach_level=saved.get("beach_level", self.beach_level.get()),
                        green_level=saved.get("green_level", self.green_level.get()),
                        mountain_level=saved.get("mountain_level", self.mountain_level.get()),
                        snow_level=saved.get("snow_level", self.snow_level.get()),
                        moisture_scale=saved.get("moisture_scale", self.moisture_scale.get()),
                        octaves=saved.get("noise_octaves", self.noise_octaves.get()) if saved.get("noise_octaves", self.noise_octaves.get()) > 0 else 0,
                        persistence=saved.get("noise_persistence", self.noise_persistence.get()),
                        lacunarity=saved.get("noise_lacunarity", self.noise_lacunarity.get()),
                        base_frequency=saved.get("noise_frequency", self.noise_base_freq.get()),
                        noise_jitter=saved.get("noise_jitter", self.noise_jitter.get()),
                        noise_sigma=saved.get("noise_sigma", self.noise_sigma.get()),
                    )
                else:
                    self._log("No saved generation settings found, using current GUI values")
                    # Use current GUI values
                    from generate import generate_terrain_for_export
                    height_map, color_map, _, _ = generate_terrain_for_export(
                        size=(self.size_w.get(), self.size_h.get()),
                        seed=self.seed.get(),
                        roughness=self.roughness.get(),
                        season=self.season.get(),
                        sea_level=self.sea_level.get(),
                        water_level=self.water_level.get(),
                        beach_level=self.beach_level.get(),
                        green_level=self.green_level.get(),
                        mountain_level=self.mountain_level.get(),
                        snow_level=self.snow_level.get(),
                        moisture_scale=self.moisture_scale.get(),
                        noise_octaves=self.noise_octaves.get(),
                        noise_persistence=self.noise_persistence.get(),
                        noise_lacunarity=self.noise_lacunarity.get(),
                        noise_frequency=self.noise_base_freq.get(),
                        noise_jitter=self.noise_jitter.get(),
                        noise_sigma=self.noise_sigma.get(),
                        smoothness=self.smoothness.get(),
                        disable_features=self.disable_features.get(),
                        feature_intensity=self.feature_intensity.get(),
                        feature_height=self.feature_height.get(),
                        zone=self._zone_spec(),
                        zone_blend=self.zone_blend_radius.get(),
                        zone_edge_displacement=self.zone_edge_displacement.get(),
                        domain_warping=self.domain_warping.get(),
                        seed_off=self.seed_off.get(),
                        noise_randomize=self.noise_randomize.get(),
                        snow_elevation=self.snow_elevation.get(),
                        world_size=(self.world_width.get(), self.world_length.get()),
                        max_height=self.max_height.get(),
                        thickness=self.thickness.get(),
                        density=self.density.get(),
                        base_radius=self.base_radius.get(),
                        peak=self.peak.get(),
                        peak_steepness=self.peak_steepness.get(),
                        peak_flatness=self.peak_flatness.get(),
                        peak_roundness=self.peak_roundness.get(),
                        base_shape=self.base_shape.get(),
                        hill_count=self.hill_count.get(),
                        hill_amplitude=self.hill_amplitude.get(),
                    )
                    # Create params object for export with biome colors
                    export_params = EnhancedTerrainParams(
                        size=(self.size_w.get(), self.size_h.get()),
                        season=self.season.get(),
                        sea_level=self.sea_level.get(),
                        water_level=self.water_level.get(),
                        beach_level=self.beach_level.get(),
                        green_level=self.green_level.get(),
                        mountain_level=self.mountain_level.get(),
                        snow_level=self.snow_level.get(),
                        moisture_scale=self.moisture_scale.get(),
                        octaves=self.noise_octaves.get() if self.noise_octaves.get() > 0 else 0,
                        persistence=self.noise_persistence.get(),
                        lacunarity=self.noise_lacunarity.get(),
                        base_frequency=self.noise_base_freq.get(),
                        noise_jitter=self.noise_jitter.get(),
                        noise_sigma=self.noise_sigma.get(),
                    )
            else:
                # Not preserving zones - use current GUI values
                from generate import generate_terrain_for_export
                height_map, color_map, _, _ = generate_terrain_for_export(
                    size=(self.size_w.get(), self.size_h.get()),
                    seed=self.seed.get(),
                    roughness=self.roughness.get(),
                    season=self.season.get(),
                    sea_level=self.sea_level.get(),
                    water_level=self.water_level.get(),
                    beach_level=self.beach_level.get(),
                    green_level=self.green_level.get(),
                    mountain_level=self.mountain_level.get(),
                    snow_level=self.snow_level.get(),
                    moisture_scale=self.moisture_scale.get(),
                    noise_octaves=self.noise_octaves.get(),
                    noise_persistence=self.noise_persistence.get(),
                    noise_lacunarity=self.noise_lacunarity.get(),
                    noise_frequency=self.noise_base_freq.get(),
                    noise_jitter=self.noise_jitter.get(),
                    noise_sigma=self.noise_sigma.get(),
                    smoothness=self.smoothness.get(),
                    disable_features=self.disable_features.get(),
                    feature_intensity=self.feature_intensity.get(),
                    feature_height=self.feature_height.get(),
                    zone=self._zone_spec(),
                    zone_blend=self.zone_blend_radius.get(),
                    zone_edge_displacement=self.zone_edge_displacement.get(),
                    domain_warping=self.domain_warping.get(),
                    seed_off=self.seed_off.get(),
                    noise_randomize=self.noise_randomize.get(),
                    snow_elevation=self.snow_elevation.get(),
                    world_size=(self.world_width.get(), self.world_length.get()),
                    max_height=self.max_height.get(),
                    thickness=self.thickness.get(),
                    density=self.density.get(),
                    base_radius=self.base_radius.get(),
                    peak=self.peak.get(),
                    peak_steepness=self.peak_steepness.get(),
                    peak_flatness=self.peak_flatness.get(),
                    peak_roundness=self.peak_roundness.get(),
                    base_shape=self.base_shape.get(),
                    hill_count=self.hill_count.get(),
                    hill_amplitude=self.hill_amplitude.get(),
                )
                # Create params object for export with biome colors
                export_params = EnhancedTerrainParams(
                    size=(self.size_w.get(), self.size_h.get()),
                    season=self.season.get(),
                    sea_level=self.sea_level.get(),
                    water_level=self.water_level.get(),
                    beach_level=self.beach_level.get(),
                    green_level=self.green_level.get(),
                    mountain_level=self.mountain_level.get(),
                    snow_level=self.snow_level.get(),
                    moisture_scale=self.moisture_scale.get(),
                    octaves=self.noise_octaves.get() if self.noise_octaves.get() > 0 else 0,
                    persistence=self.noise_persistence.get(),
                    lacunarity=self.noise_lacunarity.get(),
                    base_frequency=self.noise_base_freq.get(),
                    noise_jitter=self.noise_jitter.get(),
                    noise_sigma=self.noise_sigma.get(),
                )
            
            export_model_with_placements(
                model_path=self._loaded_model_path,
                out_path=out,
                placements=placements,
                roads=roads,
                height_map=height_map,
                color_map=color_map,
                params=export_params,
            )
            self._log(f"Export complete: {out}")
            messagebox.showinfo("Export Complete", f"Model exported to {out}")
        except Exception as e:
            self._log(f"Export failed: {e}")
            messagebox.showerror("Export Failed", str(e))'''

content = content.replace(old_export, new_export)

with open('gui.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')