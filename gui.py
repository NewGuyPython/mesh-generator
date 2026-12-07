#!/usr/bin/env python3
"""
GUI wrapper for generate.py — configure terrain, zones, placements, and export.

Usage:
    python gui.py
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import subprocess
import threading
import os
import sys
import json
import random

from terrain.project import PROJECT_EXT, save_project_file, load_project_file, import_from_placement_json
from terrain.params import EnhancedTerrainParams

def _center(parent, child):
    parent.update_idletasks()
    pw = parent.winfo_width()
    ph = parent.winfo_height()
    px = parent.winfo_x()
    py = parent.winfo_y()
    cw = child.winfo_reqwidth()
    ch = child.winfo_reqheight()
    x = px + (pw - cw) // 2
    y = py + (ph - ch) // 2
    child.geometry(f"+{max(0,x)}+{max(0,y)}")



class PlacementDialog:
    def __init__(self, parent, title="Add Placement", initial=None, available_zones=None):
        self.result = None
        self._ctrls = {}
        self._dialog = tk.Toplevel(parent)
        self._dialog.title(title)
        self._dialog.transient(parent)
        self._dialog.grab_set()
        self._dialog.geometry("540x500")
        _center(parent, self._dialog)

        self._available_zones = available_zones or []
        excluded = set(initial[3].split("|")) if initial and len(initial) > 3 and initial[3] else set()
        allowed_bands = set(initial[10].split(",")) if initial and len(initial) > 10 and initial[10] else set()
        ALL_BANDS = {"sea", "water", "beach", "green", "forest", "grassland", "rock", "snow"}

        self.vars = {
            "model": tk.StringVar(value=initial[0] if initial else ""),
            "count": tk.IntVar(value=int(initial[1]) if initial else 5),
            "fill_pct": tk.IntVar(value=0),
            "minh": tk.StringVar(value=initial[4] if initial else ""),
            "maxh": tk.StringVar(value=initial[5] if initial else ""),
            "mind": tk.IntVar(value=int(initial[6]) if initial and len(initial) > 6 and initial[6] else 0),
            "maxd": tk.IntVar(value=int(initial[7]) if initial and len(initial) > 7 and initial[7] else 0),
            "edge": tk.IntVar(value=int(initial[8]) if initial and len(initial) > 8 and initial[8] else 0),
            "scale": tk.DoubleVar(value=float(initial[9]) if initial and len(initial) > 9 and initial[9] else 1.0),
            "no_road": tk.BooleanVar(value=(initial[11] == "1") if initial and len(initial) > 11 else False),
            "road_network": tk.IntVar(value=int(initial[12]) if initial and len(initial) > 12 and initial[12] else 0),
            "raise_terrain": tk.BooleanVar(value=(initial[13] == "1") if initial and len(initial) > 13 else False),
            "foundation_radius": tk.DoubleVar(value=float(initial[14]) if initial and len(initial) > 14 and initial[14] else 0.0),
            "foundation_shape": tk.StringVar(value=initial[15] if initial and len(initial) > 15 and initial[15] else "circle"),
        }
        for b in ALL_BANDS:
            self.vars[f"ex_band_{b}"] = tk.BooleanVar(value=(b not in allowed_bands))
        for z in self._available_zones:
            self.vars[f"ex_zone_{z}"] = tk.BooleanVar(value=(z in excluded))

        d = self._dialog
        row = 0
        ttk.Label(d, text="Model file:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        f = ttk.Frame(d)
        f.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Entry(f, textvariable=self.vars["model"], width=35).pack(side="left")
        ttk.Button(f, text="Browse",
                   command=lambda: self.vars["model"].set(
                       filedialog.askopenfilename(filetypes=[("3D Models", "*.glb *.gltf *.obj"), ("All", "*.*")])
                   )).pack(side="left", padx=2)
        row += 1

        ttk.Label(d, text="Count:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        cf = ttk.Frame(d)
        cf.grid(row=row, column=1, sticky="w", padx=5)
        ttk.Spinbox(cf, from_=1, to=100, textvariable=self.vars["count"], width=6).pack(side="left")
        ttk.Label(cf, text="  Fill %:").pack(side="left", padx=(15, 2))
        ttk.Spinbox(cf, from_=0, to=100, textvariable=self.vars["fill_pct"], width=5).pack(side="left")
        ttk.Label(cf, text="(0=use count)").pack(side="left", padx=5)
        row += 1

        ttk.Label(d, text="Min / Max height:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        hf = ttk.Frame(d)
        hf.grid(row=row, column=1, sticky="w", padx=5)
        ttk.Entry(hf, textvariable=self.vars["minh"], width=8).pack(side="left")
        ttk.Label(hf, text="to").pack(side="left", padx=5)
        ttk.Entry(hf, textvariable=self.vars["maxh"], width=8).pack(side="left")
        ttk.Label(hf, text="0–1, optional").pack(side="left", padx=5)
        row += 1

        ttk.Label(d, text="Min space between:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        mdf = ttk.Frame(d)
        mdf.grid(row=row, column=1, sticky="w", padx=5)
        ttk.Spinbox(mdf, from_=0, to=100, textvariable=self.vars["mind"], width=6).pack(side="left")
        ttk.Label(mdf, text="cells (0=off)").pack(side="left", padx=5)
        ttk.Label(mdf, text="  Max cluster spread:").pack(side="left", padx=(15, 2))
        ttk.Spinbox(mdf, from_=0, to=200, textvariable=self.vars["maxd"], width=6).pack(side="left")
        ttk.Label(mdf, text="cells (0=off)").pack(side="left", padx=5)
        row += 1

        ttk.Label(d, text="Edge Margin:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ef = ttk.Frame(d)
        ef.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(ef, from_=0, to=50, variable=self.vars["edge"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(ef, textvariable=self.vars["edge"], width=3).pack(side="left", padx=6)
        ttk.Label(ef, text="cells from edge").pack(side="left")
        row += 1

        row += 1
        ttk.Label(d, text="Scale:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        sf = ttk.Frame(d)
        sf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(sf, from_=0.1, to=5.0, variable=self.vars["scale"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(sf, textvariable=self.vars["scale"], width=4).pack(side="left", padx=6)
        ttk.Label(sf, text="multiplier").pack(side="left")
        row += 1

        nrf = ttk.Frame(d)
        nrf.grid(row=row, column=0, columnspan=3, sticky="w", padx=10, pady=2)
        ttk.Checkbutton(nrf, text="Omit from road network",
                        variable=self.vars["no_road"]).pack(side="left")
        ttk.Label(nrf, text="(no road will connect to/from these placements)").pack(side="left", padx=6)
        row += 1

        ttk.Label(d, text="Road Network #:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        rnf = ttk.Frame(d)
        rnf.grid(row=row, column=1, sticky="w", padx=5)
        ttk.Spinbox(rnf, from_=0, to=20, textvariable=self.vars["road_network"], width=6).pack(side="left")
        ttk.Label(rnf, text="0 = no road, 1+ = network group ID").pack(side="left", padx=6)
        row += 1

        ttk.Checkbutton(d, text="Raise terrain above water level",
                        variable=self.vars["raise_terrain"]).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=5, pady=4)
        row += 1

        ttk.Label(d, text="Foundation radius (cells):").grid(row=row, column=0, sticky="w", padx=5, pady=4)
        ff = ttk.Frame(d)
        ff.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(ff, from_=0, to=50, variable=self.vars["foundation_radius"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(ff, textvariable=self.vars["foundation_radius"], width=4).pack(side="left", padx=4)
        ttk.Label(d, text="0=off").grid(row=row, column=2, sticky="w", padx=2)
        self._ctrls["fr"] = (None, ff, None)
        row += 1

        lbl = ttk.Label(d, text="Foundation shape:")
        lbl.grid(row=row, column=0, sticky="w", padx=5, pady=4)
        fs_cb = ttk.Combobox(d, textvariable=self.vars["foundation_shape"],
                              values=["circle", "square", "oval", "diamond"],
                              width=10, state="readonly")
        fs_cb.grid(row=row, column=1, sticky="w", padx=5)
        self._ctrls["fs"] = (lbl, fs_cb, None)
        row += 1
        row += 1

        ttk.Label(d, text="Exclude zones/biomes (checked = excluded):").grid(
            row=row, column=0, columnspan=3, sticky="w", padx=5, pady=(2, 0))
        row += 1
        exf = ttk.Frame(d)
        exf.grid(row=row, column=0, columnspan=3, sticky="w", padx=10)
        items = [(z, f"ex_zone_{z}") for z in self._available_zones] + \
                [("Sea", "ex_band_sea"), ("Water", "ex_band_water"), ("Beach", "ex_band_beach"),
                 ("Green", "ex_band_green"), ("Forest", "ex_band_forest"), ("Grassland", "ex_band_grassland"),
                 ("Rock", "ex_band_rock"), ("Snow", "ex_band_snow")]
        for i, (label, key) in enumerate(items):
            ttk.Checkbutton(exf, text=label, variable=self.vars[key]).grid(
                row=i // 4, column=i % 4, sticky="w", padx=4, pady=2)
        row += 1

        btnf = ttk.Frame(d)
        btnf.grid(row=row + 1, column=0, columnspan=3, pady=15)
        ttk.Button(btnf, text="OK", command=self._confirm).pack(side="left", padx=5)
        ttk.Button(btnf, text="Cancel", command=d.destroy).pack(side="left", padx=5)

        d.wait_window()

    def _confirm(self):
        model = self.vars["model"].get().strip()
        if not model:
            messagebox.showerror("Error", "Model file is required")
            return
        fp = self.vars["fill_pct"].get()
        options = []
        if fp > 0:
            options.append(f"fill={fp}")
        else:
            options.append(f"count={self.vars['count'].get()}")
        mh = self.vars["minh"].get().strip()
        if mh:
            options.append(f"minh={mh}")
        Mh = self.vars["maxh"].get().strip()
        if Mh:
            options.append(f"maxh={Mh}")
        mind = self.vars["mind"].get()
        if mind:
            options.append(f"mind={mind}")
        maxd = self.vars["maxd"].get()
        if maxd:
            options.append(f"maxd={maxd}")
        edge = self.vars["edge"].get()
        if edge:
            options.append(f"edge={edge}")
        scale = self.vars["scale"].get()
        if abs(scale - 1.0) > 0.01:
            options.append(f"scale={scale:.2f}")

        excluded_zones = [z for z in self._available_zones if self.vars[f"ex_zone_{z}"].get()]
        if excluded_zones:
            options.append("exclude=" + "|".join(excluded_zones))

        ALL_BANDS = {"sea", "water", "beach", "green", "forest", "grassland", "rock", "snow"}
        excluded_bands = {b for b in ALL_BANDS if self.vars[f"ex_band_{b}"].get()}
        allowed_bands = ALL_BANDS - excluded_bands
        if allowed_bands != ALL_BANDS and allowed_bands:
            options.append("bands=" + "|".join(sorted(allowed_bands)))

        if self.vars["no_road"].get():
            options.append("noroad=1")
        rn = self.vars["road_network"].get()
        if rn > 0:
            options.append(f"rn={rn}")
        if self.vars["raise_terrain"].get():
            options.append("raise=1")
        fr = self.vars["foundation_radius"].get()
        if fr > 0:
            options.append(f"fr={fr:.0f}")
        fs = self.vars["foundation_shape"].get().strip().lower()
        if fr > 0 and fs and fs != "circle":
            options.append(f"fs={fs}")
        spec = model + ":" + ",".join(options)

        e_str = "|".join(excluded_zones) if excluded_zones else ""
        bands_str = ",".join(sorted(allowed_bands)) if allowed_bands != ALL_BANDS else ""
        count_or_fill = str(fp) if fp > 0 else str(self.vars["count"].get())
        self.result = {
            "spec": spec,
            "values": (model, count_or_fill, "", e_str, mh, Mh,
                       str(mind) if mind else "", str(maxd) if maxd else "",
                       str(edge) if edge else "", f"{scale:.2f}",
                       bands_str,
                       "1" if self.vars["no_road"].get() else "",
                       str(rn) if rn else "",
                       "1" if self.vars["raise_terrain"].get() else "",
                       str(int(fr)) if fr else "",
                       fs if fr and fs != "circle" else ""),
        }
        self._dialog.destroy()


class ZoneDialog:
    # ── Which controls are visible per preset ──
    _VISIBLE = {
        "Plains":     {"fms","fmi","fmb","fmr","b","m","s","h","ns","minh","maxh","cl"},
        "Hills":      {"fms","fmi","fmb","fmr","b","m","s","h","r","ns","minh","maxh","pk","ps","pf","pr","br","bs","sw","hc","ha","cl"},
        "Hills2":     {"fms","fmi","fmb","fmr","b","m","s","h","r","ns","smo","zns","minh","maxh","pk","ps","pf","pr","br","dw","bs","sw","hc","ha","mb","mbs","eds","nv","sa","ms","ems","mcs","acs"},
        "Mountains":  {"fms","fmi","fmb","fmr","b","m","s","h","r","ns","minh","maxh","pk","ps","br","bs","sw","hc","ha","cl"},
        "Desert":     {"fms","fmi","fmb","fmr","b","m","ns","minh","maxh","cl"},
        "Forest":     {"fms","fmi","fmb","fmr","b","m","s","h","r","ns","minh","maxh","pk","ps","br","bs","sw","hc","ha","cl"},
        "Craters":    {"fms","fmi","fmb","fmr","c","cw","cs","b","m","ns","minh","maxh","cl"},
        "Swamp":      {"fms","fmi","fmb","fmr","wp","swl","b","m","s","h","r","ns","f","minh","maxh","pk","ps","br","bs","sw","hc","ha","cl"},
        "Plateau":    {"fms","fmi","fmb","fmr","b","ns","f","minh","maxh","cl"},
        "Valley":     {"fms","fmi","fmb","fmr","c","cs","b","m","s","h","ns","minh","maxh","pk","ps","br","bs","sw","hc","ha","cl"},
        "Tundra":     {"fms","fmi","fmb","fmr","b","m","s","h","r","ns","minh","maxh","pk","ps","br","bs","sw","hc","ha","cl"},
        "Lake":       {"iswater","ld","ls","lb","le","lr","cl","ns"},
        "Lake2":      {"iswater","ld","ls","lb","le","lr","cl","ln","ns"},
        "Grassland":  {"fms","fmi","fmb","fmr","b","m","s","h","r","ns","minh","maxh","pk","ps","br","bs","sw","hc","ha","cl"},
    }
    ZONE_PRESETS = {
        "Plains":   {"name":"plains","pct":70, "c":0,"b":0,"m":0,"s":1,"h":1,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1},
        "Hills":    {"name":"hills","pct":100, "c":0,"b":0.05,"m":0,"s":1.5,"h":1.3,"r":0.02,"f":False,"cw":0.35,"cs":1.0,"pk":0.8,"ps":1.5,"pf":0.0,"pr":0.0,"br":0.5,"bs":"circle","sw":"","hc":1,"ha":1.2,"smo":0,"zns":0,"mbs":5,"eds":1},
        "Hills2":   {"name":"hills2","pct":50, "c":0,"b":0.08,"m":0.05,"s":2.0,"h":2.0,"r":0.03,"f":False,"cw":0.35,"cs":1.0,"pk":1.0,"ps":1.8,"pf":0.0,"pr":0.0,"br":0.4,"bs":"oval","sw":"circle:50,oval:30,square:15,diamond:5","hc":2,"ha":1.3,"smo":0,"zns":0,"mbs":5,"eds":1},
        "Mountains":{"name":"mountains","pct":20, "c":0,"b":0.15,"m":0.1,"s":3.0,"h":3.0,"r":0.08,"f":False,"cw":0.35,"cs":1.0,"pk":1.5,"ps":2.5,"pf":0.1,"pr":0.0,"br":0.25,"bs":"oval","sw":"circle:30,oval:40,square:20,diamond:10","hc":2,"ha":1.8,"smo":0,"zns":0,"mbs":5,"eds":1},
        "Desert":   {"name":"desert","pct":40, "c":0,"b":0,"m":-0.3,"s":1,"h":1,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1},
        "Forest":   {"name":"forest","pct":40, "c":0,"b":0.05,"m":0.2,"s":1.2,"h":1.2,"r":0.02,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1, "minh":0.25, "maxh":0.75},
        "Craters":  {"name":"craters","pct":20, "c":0.35,"b":-0.1,"m":0.3,"s":1,"h":1,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1},
        "Swamp":    {"name":"swamp","pct":25, "c":0,"b":-0.05,"m":0.4,"s":0.8,"h":0.8,"r":0.08,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1,"wp":True,"swl":0.4},
        "Plateau":  {"name":"plateau","pct":20, "c":0,"b":0.2,"m":0,"s":1,"h":1,"r":0,"f":True,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1},
        "Valley":   {"name":"valley","pct":20, "c":0.15,"b":-0.15,"m":0.2,"s":1,"h":0.8,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1},
        "Tundra":   {"name":"tundra","pct":20, "c":0,"b":0.2,"m":-0.2,"s":1,"h":1,"r":0.03,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1},
        "Lake":     {"name":"lake","pct":30, "c":0,"b":0,"m":0,"s":1,"h":1,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1,"iswater":True,"ld":0.3,"ls":1.0,"lb":0.2,"le":1.0,"lr":1.0},
        "Lake2":    {"name":"lake2","pct":30, "c":0,"b":0,"m":0,"s":1,"h":1,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1,"iswater":True,"ld":0.25,"ls":1.0,"lb":0.3,"le":1.0,"lr":1.0,"ln":0.05,"cl":2.0},
        "Grassland": {"name":"grassland","pct":30, "c":0,"b":0,"m":0,"s":1,"h":1,"r":0,"f":False,"cw":0.35,"cs":1.0,"pk":0,"ps":1,"br":0.5,"bs":"circle","sw":"","hc":1, "minh":0.15, "maxh":0.65},
    }

    def __init__(self, parent, title="Add Zone", initial=None, main_gui=None):
        self.result = None
        self._dialog = tk.Toplevel(parent)
        self._dialog.title(title)
        self._dialog.transient(parent)
        self._dialog.grab_set()
        self._main_gui = main_gui
        _center(parent, self._dialog)

        if initial:
            name = initial[0]
            pct = int(initial[1])
            opts = self._parse_opts(initial[2])
            if name.lower() in ("water", "ocean", "sea", "lake", "lake2"):
                opts.setdefault("iswater", True)
        else:
            name = "plains"
            pct = 100
            opts = {}

        self.vars = {
            "name": tk.StringVar(value=name),
            "pct": tk.IntVar(value=pct),
            "crater_depth": tk.DoubleVar(value=opts.get("c", 0.0)),
            "height_bias": tk.DoubleVar(value=opts.get("b", 0.0)),
            "moisture_bias": tk.DoubleVar(value=opts.get("m", 0.0)),
            "flatten": tk.BooleanVar(value=opts.get("f", False)),
            "steepness": tk.DoubleVar(value=opts.get("s", 1.0)),
            "roughness_noise": tk.DoubleVar(value=opts.get("r", 0.0)),
            "height_multiplier": tk.DoubleVar(value=opts.get("h", 1.0)),
            "noise_strength": tk.DoubleVar(value=opts.get("ns", 0.0)),
            "crater_water_fill": tk.DoubleVar(value=opts.get("cw", 0.35)),
            "crater_steepness": tk.DoubleVar(value=opts.get("cs", 1.0)),
            "peak": tk.DoubleVar(value=opts.get("pk", 0.0)),
            "peak_steepness": tk.DoubleVar(value=opts.get("ps", 1.0)),
            "peak_flatness": tk.DoubleVar(value=opts.get("pf", 0.0)),
            "peak_roundness": tk.DoubleVar(value=opts.get("pr", 0.0)),
            "base_radius": tk.DoubleVar(value=opts.get("br", 0.5)),
            "domain_warping": tk.DoubleVar(value=opts.get("dw", 0.0)),
            "base_shape": tk.StringVar(value=opts.get("bs", "circle")),
            "shape_weights": tk.StringVar(value=opts.get("sw", "")),
            "hill_count": tk.IntVar(value=opts.get("hc", 1)),
            "hill_amplitude": tk.DoubleVar(value=opts.get("ha", 1.0)),
            "smoothness": tk.DoubleVar(value=opts.get("smo", 0.0)),
            "zone_noise_sigma": tk.DoubleVar(value=opts.get("zns", 0.0)),
            "iswater": tk.BooleanVar(value=opts.get("iswater", False)),
            "water_paint_only": tk.BooleanVar(value=opts.get("wp", False)),
            "swamp_water_level": tk.DoubleVar(value=opts.get("swl", 0.35)),
            "min_height": tk.DoubleVar(value=opts.get("minh", 0.0)),
            "max_height": tk.DoubleVar(value=opts.get("maxh", 1.0)),
            "contiguous": tk.BooleanVar(value=opts.get("ctg", False)),
            "random_location": tk.BooleanVar(value=opts.get("rl", True)),
            "lake_depth": tk.DoubleVar(value=opts.get("ld", 0.0)),
            "lake_slope": tk.DoubleVar(value=opts.get("ls", 0.0)),
            "lake_bed": tk.DoubleVar(value=opts.get("lb", 0.0)),
            "lake_edge": tk.DoubleVar(value=opts.get("le", 1.0)),
            "lake_radius": tk.DoubleVar(value=opts.get("lr", 1.0)),
            "clump_scale": tk.DoubleVar(value=opts.get("cl", 1.0)),
            "avg_clump_size": tk.DoubleVar(value=opts.get("acs", 0.0)),
            "min_clump_size": tk.DoubleVar(value=opts.get("mcs", 0.0)),
            "lake_noise": tk.DoubleVar(value=opts.get("ln", 0.0)),
            "fm_scale": tk.DoubleVar(value=opts.get("fms", 2.0)),
            "fm_intensity": tk.DoubleVar(value=opts.get("fmi", 0.0)),
            "fm_bias": tk.DoubleVar(value=opts.get("fmb", 0.0)),
            "fm_random": tk.BooleanVar(value=opts.get("fmr", False)),
            "match_base": tk.BooleanVar(value=opts.get("mb", False)),
            "base_blend": tk.DoubleVar(value=opts.get("mbs", 5.0)),
            "drop_strength": tk.DoubleVar(value=opts.get("eds", 1.0)),
            "no_valleys": tk.BooleanVar(value=opts.get("nv", False)),
            "force_full_percentage": tk.BooleanVar(value=str(opts.get("ffp", False)).lower() in ("1", "true", "yes", "true")),
            "max_steepness": tk.DoubleVar(value=opts.get("ms", 1.0)),
            "edge_max_steepness": tk.DoubleVar(value=opts.get("ems", 1.0)),
            "steepness_always": tk.BooleanVar(value=opts.get("sa", False)),
        }

        d = self._dialog
        self._ctrls = {}  # control_key -> (label_widget, value_widget)
        row = 0

        # Scrollable wrapper
        canvas = tk.Canvas(d, highlightthickness=0)
        scrollbar = ttk.Scrollbar(d, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        d.grid_rowconfigure(0, weight=1)
        d.grid_columnconfigure(0, weight=1)
        d.geometry("600x500")
        d.minsize(480, 300)

        def _on_mousewheel(event):
            try:
                if canvas.winfo_exists():
                    canvas.yview_scroll(-1 * (event.delta // 120), "units")
            except:
                pass
        def _on_enter(event):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
        def _on_leave(event):
            canvas.unbind_all("<MouseWheel>")
        canvas.bind("<Enter>", _on_enter)
        canvas.bind("<Leave>", _on_leave)

        self._inner = inner
        d = inner  # place widgets on the inner frame
        if not initial:
            ttk.Label(d, text="Preset:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
            self.preset_var = tk.StringVar()
            pcombo = ttk.Combobox(d, textvariable=self.preset_var,
                                  values=list(self.ZONE_PRESETS.keys()),
                                  width=18, state="readonly")
            pcombo.grid(row=row, column=1, sticky="w", padx=5)
            pcombo.bind("<<ComboboxSelected>>", self._apply_preset)
            ttk.Button(d, text="Apply", command=self._apply_preset_btn).grid(row=row, column=2, padx=2)
            row += 1

        ttk.Label(d, text="Zone name:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(d, textvariable=self.vars["name"], width=20).grid(row=row, column=1, sticky="w", padx=5)
        row += 1

        ttk.Label(d, text="Percentage:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(d, from_=1, to=100, textvariable=self.vars["pct"], width=8).grid(row=row, column=1, sticky="w", padx=5)
        row += 1

        self._add_ctrl("iswater", ttk.Checkbutton(d, text="Water zone", variable=self.vars["iswater"]),
                       row, colspan=2)
        row += 1

        ttk.Checkbutton(d, text="Water paint only (no height fill)", variable=self.vars["water_paint_only"]).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=5, pady=4)
        row += 1

        ctf = ttk.Frame(d)
        ctf.grid(row=row, column=0, columnspan=3, sticky="w", padx=5, pady=4)
        ttk.Checkbutton(ctf, text="Contiguous zone (Voronoi)", variable=self.vars["contiguous"]).pack(side="left")
        ttk.Checkbutton(ctf, text="Random location", variable=self.vars["random_location"]).pack(side="left", padx=(12, 0))
        row += 1

        lbl, swf = self._add_ctrl("swl", ttk.Frame(d), row,
                                  "Swamp water elevation:")
        ttk.Scale(swf, from_=0.0, to=1.0, variable=self.vars["swamp_water_level"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(swf, textvariable=self.vars["swamp_water_level"], width=4).pack(side="left", padx=4)
        ttk.Label(swf, text="0=low 1=high").pack(side="left")
        row += 1

        ttk.Separator(d, orient="horizontal").grid(row=row, column=0, columnspan=3, sticky="ew", pady=4)
        row += 1

        lbl, cf = self._add_ctrl("c", ttk.Frame(d), row, "Crater Depth (c):", "0=off, 2=max")
        ttk.Scale(cf, from_=0.0, to=2.0, variable=self.vars["crater_depth"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(cf, textvariable=self.vars["crater_depth"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, cwf = self._add_ctrl("cw", ttk.Frame(d), row, "Crater Water Fill (cw):", "0-0.5")
        ttk.Scale(cwf, from_=0.0, to=0.5, variable=self.vars["crater_water_fill"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(cwf, textvariable=self.vars["crater_water_fill"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, csf = self._add_ctrl("cs", ttk.Frame(d), row, "Crater Steepness (cs):", "<1=gentle >1=steep")
        ttk.Scale(csf, from_=0.5, to=3.0, variable=self.vars["crater_steepness"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(csf, textvariable=self.vars["crater_steepness"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, hf = self._add_ctrl("b", ttk.Frame(d), row, "Height Bias (b):", "sea\u2192max")
        ttk.Scale(hf, from_=-1.0, to=1.0, variable=self.vars["height_bias"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(hf, textvariable=self.vars["height_bias"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, mf = self._add_ctrl("m", ttk.Frame(d), row, "Moisture Bias (m):", "")
        ttk.Scale(mf, from_=-1.0, to=1.0, variable=self.vars["moisture_bias"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(mf, textvariable=self.vars["moisture_bias"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, sf = self._add_ctrl("s", ttk.Frame(d), row, "Steepness (s):", "")
        ttk.Scale(sf, from_=0.1, to=5.0, variable=self.vars["steepness"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(sf, textvariable=self.vars["steepness"], width=4).pack(side="left", padx=4)
        row += 1

        saf = ttk.Frame(d)
        saf.grid(row=row, column=0, columnspan=3, sticky="w", padx=10)
        ttk.Checkbutton(saf, text="Steepness Always (sa)", variable=self.vars["steepness_always"]).pack(side="left")
        row += 1

        lbl, hmf = self._add_ctrl("h", ttk.Frame(d), row, "Height Mult (h):", "0.1-10x")
        ttk.Scale(hmf, from_=0.1, to=10.0, variable=self.vars["height_multiplier"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(hmf, textvariable=self.vars["height_multiplier"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, rf = self._add_ctrl("r", ttk.Frame(d), row, "Roughness Noise (r):", "")
        ttk.Scale(rf, from_=0.0, to=1.0, variable=self.vars["roughness_noise"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(rf, textvariable=self.vars["roughness_noise"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, nsf = self._add_ctrl("ns", ttk.Frame(d), row, "Noise Strength (ns):", "extra fractal noise in zone (−=smooth +=rough)")
        ttk.Scale(nsf, from_=-1.0, to=1.0, variable=self.vars["noise_strength"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(nsf, textvariable=self.vars["noise_strength"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, smf = self._add_ctrl("smo", ttk.Frame(d), row, "Smoothness (smo):", "gaussian blur 0-10 on zone height")
        ttk.Scale(smf, from_=0.0, to=10.0, variable=self.vars["smoothness"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(smf, textvariable=self.vars["smoothness"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, znf = self._add_ctrl("zns", ttk.Frame(d), row, "Noise Sigma (zns):", "gaussian blur 0-5 on zone noise")
        ttk.Scale(znf, from_=0.0, to=5.0, variable=self.vars["zone_noise_sigma"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(znf, textvariable=self.vars["zone_noise_sigma"], width=4).pack(side="left", padx=4)
        row += 1

        self._add_ctrl("f", ttk.Checkbutton(d, text="Flatten (f)", variable=self.vars["flatten"]),
                       row, colspan=2)
        row += 1

        lbl, minf = self._add_ctrl("minh", ttk.Frame(d), row, "Min Height:", "floor")
        ttk.Scale(minf, from_=0.0, to=1.0, variable=self.vars["min_height"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(minf, textvariable=self.vars["min_height"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, maxf = self._add_ctrl("maxh", ttk.Frame(d), row, "Max Height:", "ceiling")
        ttk.Scale(maxf, from_=0.0, to=1.0, variable=self.vars["max_height"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(maxf, textvariable=self.vars["max_height"], width=4).pack(side="left", padx=4)
        row += 1

        # Lake-specific controls
        lbl, ldf = self._add_ctrl("ld", ttk.Frame(d), row, "Lake Depth (ld):", "0=off, >0=depth below water")
        ttk.Scale(ldf, from_=0.0, to=0.5, variable=self.vars["lake_depth"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(ldf, textvariable=self.vars["lake_depth"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, lsf = self._add_ctrl("ls", ttk.Frame(d), row, "Lake Slope (ls):", ">0 smooths steep edges (lake2) / wider beach (lake)")
        ttk.Scale(lsf, from_=0.0, to=3.0, variable=self.vars["lake_slope"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(lsf, textvariable=self.vars["lake_slope"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, lbf = self._add_ctrl("lb", ttk.Frame(d), row, "Lake Bed (lb):", "0=pointy >0=flat center")
        ttk.Scale(lbf, from_=0.0, to=0.8, variable=self.vars["lake_bed"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(lbf, textvariable=self.vars["lake_bed"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, lef = self._add_ctrl("le", ttk.Frame(d), row, "Lake Edge (le):", "<1=wide >1=sharp")
        ttk.Scale(lef, from_=0.3, to=5.0, variable=self.vars["lake_edge"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(lef, textvariable=self.vars["lake_edge"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, lrf = self._add_ctrl("lr", ttk.Frame(d), row, "Lake Radius (lr):", "<1=smaller >1=larger")
        ttk.Scale(lrf, from_=0.2, to=2.0, variable=self.vars["lake_radius"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(lrf, textvariable=self.vars["lake_radius"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, lnf = self._add_ctrl("ln", ttk.Frame(d), row, "Lake Noise (ln):", "extra roughness in lake area")
        ttk.Scale(lnf, from_=0.0, to=0.3, variable=self.vars["lake_noise"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(lnf, textvariable=self.vars["lake_noise"], width=4).pack(side="left", padx=4)
        row += 1

        ttk.Separator(d, orient="horizontal").grid(row=row, column=0, columnspan=3, sticky="ew", pady=4)
        row += 1

        ttk.Label(d, text="Per-Zone Feature Masks (Voronoi patches within this zone only):",
                  font=("", 9, "bold")).grid(row=row, column=0, columnspan=3, sticky="w", padx=5, pady=(4, 2))
        row += 1

        fmr_cb = ttk.Checkbutton(d, text="Random Zone FM Seed (fmr) -- unchecked=fixed per zone name, checked=new every gen",
                        variable=self.vars["fm_random"])
        fmr_cb.grid(row=row, column=0, columnspan=3, sticky="w", padx=5, pady=4)
        self._ctrls["fmr"] = (fmr_cb, fmr_cb, None)
        row += 1

        lbl, fms_f = self._add_ctrl("fms", ttk.Frame(d), row, "Zone FM Cell Size (fms):",
            "Voronoi cell size; <0.7=fewer/larger blobs  >3=more/smaller blobs")
        ttk.Scale(fms_f, from_=0.5, to=5.0, variable=self.vars["fm_scale"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(fms_f, textvariable=self.vars["fm_scale"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, fmi_f = self._add_ctrl("fmi", ttk.Frame(d), row, "Zone FM Intensity (fmi):",
            "Height change from Voronoi blobs; 0=off  +0.5=gentle bumps  +1=strong ridges  -0.5=gentle dips")
        ttk.Scale(fmi_f, from_=-1.0, to=1.0, variable=self.vars["fm_intensity"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(fmi_f, textvariable=self.vars["fm_intensity"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, fmb_f = self._add_ctrl("fmb", ttk.Frame(d), row, "Zone FM Bias (fmb):",
            "Where the blobs concentrate; -1=center  -0.5=mostly center  0=spread evenly  +0.5=mostly edges  +1=zone boundary")
        ttk.Scale(fmb_f, from_=-1.0, to=1.0, variable=self.vars["fm_bias"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(fmb_f, textvariable=self.vars["fm_bias"], width=4).pack(side="left", padx=4)
        row += 1

        ttk.Separator(d, orient="horizontal").grid(row=row, column=0, columnspan=3, sticky="ew", pady=4)
        row += 1

        # Clump Settings for non-contiguous mode
        clf = ttk.LabelFrame(d, text="Clump Settings (Non-Contiguous Mode)", padding=6)
        clf.grid(row=row, column=0, columnspan=3, sticky="ew", pady=4, padx=5)
        clf.columnconfigure(1, weight=1)
        clr = 0

        # Clump Scale
        ttk.Label(clf, text="Clump Scale (cl):").grid(row=clr, column=0, sticky="w", padx=5, pady=4)
        csf = ttk.Frame(clf)
        csf.grid(row=clr, column=1, sticky="ew", padx=5, pady=4)
        ttk.Scale(csf, from_=0.1, to=5.0, variable=self.vars["clump_scale"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Entry(csf, textvariable=self.vars["clump_scale"], width=6).pack(side="left", padx=(6, 0))
        ttk.Label(clf, text=">1=larger clumps for zone shapes").grid(row=clr, column=2, sticky="w", padx=5)
        clr += 1

        # Average Clump Size
        ttk.Label(clf, text="Avg Clump Size (acs):").grid(row=clr, column=0, sticky="w", padx=5, pady=4)
        acsf = ttk.Frame(clf)
        acsf.grid(row=clr, column=1, sticky="ew", padx=5, pady=4)
        ttk.Scale(acsf, from_=0.0, to=50.0, variable=self.vars["avg_clump_size"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Entry(acsf, textvariable=self.vars["avg_clump_size"], width=6).pack(side="left", padx=(6, 0))
        ttk.Label(clf, text="Average size of zone clumps in pixels").grid(row=clr, column=2, sticky="w", padx=5)
        clr += 1

        # Min Clump Size
        ttk.Label(clf, text="Min Clump Size (mcs):").grid(row=clr, column=0, sticky="w", padx=5, pady=4)
        mcsf = ttk.Frame(clf)
        mcsf.grid(row=clr, column=1, sticky="ew", padx=5, pady=4)
        ttk.Scale(mcsf, from_=0.0, to=100.0, variable=self.vars["min_clump_size"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(mcsf, textvariable=self.vars["min_clump_size"], width=6).pack(side="left", padx=(6, 0))
        ttk.Label(clf, text="Filter out small clumps (in pixels)").grid(row=clr, column=2, sticky="w", padx=5)
        clr += 1

        # Force Full Percentage
        fff = ttk.Frame(clf)
        fff.grid(row=clr, column=0, columnspan=3, sticky="w", padx=10)
        ttk.Checkbutton(fff, text="Force Full Percentage (ffp)", variable=self.vars["force_full_percentage"]).pack(side="left")
        clr += 1

        row += 1

        ttk.Separator(d, orient="horizontal").grid(row=row, column=0, columnspan=3, sticky="ew", pady=4)
        row += 1

        lbl, pkf = self._add_ctrl("pk", ttk.Frame(d), row, "Peak Magnitude (pk):",
            "Height added at zone center; negative=valley/depression 0=off positive=raised hill/peak")
        ttk.Scale(pkf, from_=-2.0, to=2.0, variable=self.vars["peak"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(pkf, textvariable=self.vars["peak"], width=6).pack(side="left", padx=(6, 0))
        row += 1

        lbl, psf = self._add_ctrl("ps", ttk.Frame(d), row, "Peak Steepness (ps):",
            "How sharply the hill falls off; <0=inverted dip  0=flat top  >0=steeper cone  1=linear  2=quadratic  3=cubic")
        ttk.Scale(psf, from_=-3.0, to=3.0, variable=self.vars["peak_steepness"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(psf, textvariable=self.vars["peak_steepness"], width=6).pack(side="left", padx=(6, 0))
        row += 1

        lbl, pff = self._add_ctrl("pf", ttk.Frame(d), row, "Peak Flatness (pf):",
            "Flat top width; 0=sharp peak  0.5=half-width flat  1=mesa/flat top")
        ttk.Scale(pff, from_=0.0, to=1.0, variable=self.vars["peak_flatness"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(pff, textvariable=self.vars["peak_flatness"], width=6).pack(side="left", padx=(6, 0))
        row += 1

        lbl, prf = self._add_ctrl("pr", ttk.Frame(d), row, "Peak Roundness (pr):",
            "Hill roundness; 0=parabolic  1=quarter-circle  2=very round  3=extremely round")
        ttk.Scale(prf, from_=0.0, to=3.0, variable=self.vars["peak_roundness"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(prf, textvariable=self.vars["peak_roundness"], width=6).pack(side="left", padx=(6, 0))
        row += 1

        lbl, brf = self._add_ctrl("br", ttk.Frame(d), row, "Base Width (br):",
            "Hill radius relative to zone; <0.5=narrow/steep mound >0.5=wide/gentle spread")
        ttk.Scale(brf, from_=0.1, to=1.0, variable=self.vars["base_radius"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(brf, textvariable=self.vars["base_radius"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, dwf = self._add_ctrl("dw", ttk.Frame(d), row, "Domain Warping (dw):",
            "Adds organic flow to hill shape; 0=standard 1=intense distortion")
        ttk.Scale(dwf, from_=0.0, to=1.0, variable=self.vars["domain_warping"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(dwf, textvariable=self.vars["domain_warping"], width=4).pack(side="left", padx=4)
        row += 1

        lbl = ttk.Label(d, text="Base Shape (bs):")
        lbl.grid(row=row, column=0, sticky="w", padx=5, pady=4)
        bs_tip = ttk.Label(d, text="circle=round  oval=stretched  square=blocky  diamond=pointy")
        bs_tip.grid(row=row, column=2, sticky="w", padx=2)
        bs_cb = ttk.Combobox(d, textvariable=self.vars["base_shape"],
                              values=["circle", "oval", "square", "diamond"],
                              width=12, state="readonly")
        bs_cb.grid(row=row, column=1, sticky="w", padx=5)
        self._ctrls["bs"] = (lbl, bs_cb, bs_tip)
        row += 1

        lbl = ttk.Label(d, text="Shape Mix (sw):")
        lbl.grid(row=row, column=0, sticky="w", padx=5, pady=4)
        sw_e = ttk.Entry(d, textvariable=self.vars["shape_weights"], width=24)
        sw_e.grid(row=row, column=1, sticky="w", padx=5)
        sw_tip = ttk.Label(d, text="e.g. circle:50,oval:30,square:20  (must sum to 100)")
        sw_tip.grid(row=row, column=2, sticky="w", padx=2)
        self._ctrls["sw"] = (lbl, sw_e, sw_tip)
        row += 1

        lbl = ttk.Label(d, text="Hills per Zone (hc):")
        lbl.grid(row=row, column=0, sticky="w", padx=5, pady=4)
        hc_tip = ttk.Label(d, text="0=off  1=single centered hill  >1=multiple random hills")
        hc_tip.grid(row=row, column=2, sticky="w", padx=2)
        hc_s = ttk.Spinbox(d, from_=0, to=20, textvariable=self.vars["hill_count"], width=6)
        hc_s.grid(row=row, column=1, sticky="w", padx=5)
        self._ctrls["hc"] = (lbl, hc_s, hc_tip)
        row += 1

        lbl, haf = self._add_ctrl("ha", ttk.Frame(d), row, "Hill Amplitude (ha):",
            "Multiplier for peak magnitude per hill; higher=more pronounced, lower=subtle terrain")
        ttk.Scale(haf, from_=0.0, to=3.0, variable=self.vars["hill_amplitude"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(haf, textvariable=self.vars["hill_amplitude"], width=4).pack(side="left", padx=4)
        row += 1

        mb_cb = ttk.Checkbutton(d, text="Match base to surrounding mesh (mb)", variable=self.vars["match_base"])
        mb_cb.grid(row=row, column=0, columnspan=3, sticky="w", padx=5, pady=4)
        self._ctrls["mb"] = (mb_cb, mb_cb, None)
        row += 1

        lbl, mbf = self._add_ctrl("mbs", ttk.Frame(d), row, "Base Blend Width (mbs):",
            "Smooth transition pixels at zone edge; higher=wider gentler blend")
        ttk.Scale(mbf, from_=0.0, to=40.0, variable=self.vars["base_blend"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(mbf, textvariable=self.vars["base_blend"], width=4).pack(side="left", padx=4)
        row += 1

        lbl, edf = self._add_ctrl("eds", ttk.Frame(d), row, "Edge Drop (eds):",
            "Extends the blend width; 1=standard 2=2x wider 4=4x wider (smoother transition)")
        ttk.Scale(edf, from_=0.0, to=4.0, variable=self.vars["drop_strength"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(edf, textvariable=self.vars["drop_strength"], width=4).pack(side="left", padx=4)
        row += 1

        # No Valleys checkbox (Hills2)
        nvf = ttk.Frame(d)
        nvf.grid(row=row, column=0, columnspan=3, sticky="w", padx=10)
        ttk.Checkbutton(nvf, text="No Valleys (nv)", variable=self.vars["no_valleys"]).pack(side="left")
        row += 1

        lbl, msf = self._add_ctrl("ms", ttk.Frame(d), row, "Max Steepness (ms):",
            "0=completely flat  0.5=gentle  1=full terrain variation")
        ttk.Scale(msf, from_=0.0, to=1.0, variable=self.vars["max_steepness"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(msf, textvariable=self.vars["max_steepness"], width=6).pack(side="left", padx=(6, 0))
        row += 1

        lbl, emsf = self._add_ctrl("ems", ttk.Frame(d), row, "Edge Max Steepness (ems):",
            "0=flat edge (no drop-off)  0.5=gentle  1=no constraint")
        ttk.Scale(emsf, from_=0.0, to=1.0, variable=self.vars["edge_max_steepness"],
                  orient="horizontal", length=180).pack(side="left")
        ttk.Entry(emsf, textvariable=self.vars["edge_max_steepness"], width=6).pack(side="left", padx=(6, 0))
        row += 1

        btnf = ttk.Frame(d)
        btnf.grid(row=row, column=0, columnspan=3, pady=12)
        ttk.Button(btnf, text="OK", command=self._confirm).pack(side="left", padx=5)
        ttk.Button(btnf, text="Cancel", command=self._dialog.destroy).pack(side="left", padx=5)

        if not initial:
            self._update_visibility("Plains")
        elif self.vars["name"].get().strip().lower() == "lake2":
            self._update_visibility("Lake2")
        elif self.vars["iswater"].get():
            self._update_visibility("Lake")
        else:
            self._show_all()

        d.wait_window()

    def _apply_preset(self, event=None):
        self._apply_preset_btn()

    def _apply_preset_btn(self):
        key = self.preset_var.get()
        if key not in self.ZONE_PRESETS:
            return
        p = self.ZONE_PRESETS[key]
        self.vars["name"].set(p["name"])
        self.vars["pct"].set(p["pct"])
        self.vars["crater_depth"].set(p["c"])
        self.vars["height_bias"].set(p["b"])
        self.vars["moisture_bias"].set(p["m"])
        self.vars["steepness"].set(p["s"])
        self.vars["height_multiplier"].set(p["h"])
        self.vars["roughness_noise"].set(p["r"])
        self.vars["flatten"].set(p["f"])
        self.vars["crater_water_fill"].set(p["cw"])
        self.vars["crater_steepness"].set(p["cs"])
        self.vars["peak"].set(p["pk"])
        self.vars["peak_steepness"].set(p["ps"])
        self.vars["peak_flatness"].set(p.get("pf", 0.0))
        self.vars["peak_roundness"].set(p.get("pr", 0.0))
        self.vars["base_radius"].set(p.get("br", 0.5))
        self.vars["domain_warping"].set(p.get("dw", 0.0))
        self.vars["base_shape"].set(p.get("bs", "circle"))
        self.vars["shape_weights"].set(p.get("sw", ""))
        self.vars["hill_count"].set(p.get("hc", 1))
        self.vars["hill_amplitude"].set(p.get("ha", 1.0))
        self.vars["iswater"].set(p.get("iswater", False))
        self.vars["water_paint_only"].set(p.get("wp", False))
        self.vars["swamp_water_level"].set(p.get("swl", 0.35))
        self.vars["min_height"].set(p.get("minh", 0.0))
        self.vars["max_height"].set(p.get("maxh", 1.0))
        self.vars["contiguous"].set(p.get("ctg", False))
        self.vars["random_location"].set(p.get("rl", True))
        self.vars["lake_depth"].set(p.get("ld", 0.0))
        self.vars["lake_slope"].set(p.get("ls", 0.0))
        self.vars["lake_bed"].set(p.get("lb", 0.0))
        self.vars["lake_edge"].set(p.get("le", 1.0))
        self.vars["lake_radius"].set(p.get("lr", 1.0))
        self.vars["lake_noise"].set(p.get("ln", 0.0))
        self.vars["noise_strength"].set(p.get("ns", 0.0))
        self.vars["clump_scale"].set(p.get("cl", 1.0))
        self.vars["avg_clump_size"].set(p.get("acs", 0.0))
        self.vars["min_clump_size"].set(p.get("mcs", 0.0))
        self.vars["fm_scale"].set(p.get("fms", 2.0))
        self.vars["fm_intensity"].set(p.get("fmi", 0.0))
        self.vars["fm_bias"].set(p.get("fmb", 0.0))
        self.vars["fm_random"].set(p.get("fmr", False))
        self.vars["smoothness"].set(p.get("smo", 0.0))
        self.vars["zone_noise_sigma"].set(p.get("zns", 0.0))
        self.vars["match_base"].set(p.get("mb", False))
        self.vars["base_blend"].set(p.get("mbs", 5.0))
        self.vars["drop_strength"].set(p.get("eds", 1.0))
        self.vars["no_valleys"].set(p.get("nv", False))
        self.vars["force_full_percentage"].set(p.get("ffp", False))
        self.vars["steepness_always"].set(p.get("sa", False))
        self.vars["max_steepness"].set(p.get("ms", 1.0))
        self.vars["edge_max_steepness"].set(p.get("ems", 1.0))
        self._update_visibility(key)

    def _add_ctrl(self, key, value_widget, row, label_text=None, tip_text=None, colspan=None):
        parent = getattr(self, "_inner", self._dialog)
        lbl = None
        tip = None
        if label_text:
            lbl = ttk.Label(parent, text=label_text)
            lbl.grid(row=row, column=0, sticky="w", padx=5, pady=4)
        if tip_text:
            tip = ttk.Label(parent, text=tip_text)
            tip.grid(row=row, column=2, sticky="w", padx=2)
        if colspan:
            value_widget.grid(row=row, column=0, columnspan=colspan, sticky="w", padx=5, pady=4)
        elif isinstance(value_widget, ttk.Frame):
            value_widget.grid(row=row, column=1, sticky="ew", padx=5)
        elif value_widget.winfo_class() not in ("TCheckbutton",):
            value_widget.grid(row=row, column=1, sticky="w", padx=5)
        self._ctrls[key] = (lbl, value_widget, tip)
        return lbl, value_widget

    def _update_visibility(self, preset_key):
        visible = self._VISIBLE.get(preset_key, set())
        for key, (lbl, w, tip) in self._ctrls.items():
            should_show = key in visible
            self._grid_toggle(lbl, should_show)
            self._grid_toggle(w, should_show)
            self._grid_toggle(tip, should_show)

    def _show_all(self):
        _hide = {"ld", "ls", "lb", "le", "lr", "ln",
                 "c", "cw", "cs"}
        for key, (lbl, w, tip) in self._ctrls.items():
            self._grid_toggle(lbl, key not in _hide)
            self._grid_toggle(w, key not in _hide)
            self._grid_toggle(tip, key not in _hide)

    @staticmethod
    def _grid_toggle(w, show):
        if w is None:
            return
        if show:
            if not w.winfo_manager():
                w.grid()
        else:
            try:
                w.grid_remove()
            except tk.TclError:
                pass

    @staticmethod
    def _parse_opts(opt_str: str) -> dict:
        """Parse options string, handling shape_weights (sw) which contains commas and colons."""
        opts = {}
        
        # The format is: key=value,key=value,sw=circle:50,oval:30,key=value
        # We need to extract sw=... value which may contain commas and colons
        # Strategy: find the sw= or shape_weights= and extract until next key=value or end
        
        import re
        
        # Find sw= or shape_weights= 
        sw_value = None
        remaining = opt_str
        
        # Use a more robust approach: split by , then reconstruct
        parts = opt_str.split(",")
        i = 0
        while i < len(parts):
            part = parts[i].strip()
            if part.startswith("sw=") or part.startswith("shape_weights="):
                # This part starts the sw value
                k, v = part.split("=", 1)
                sw_value = v.strip()
                # Continue collecting parts until we hit a part that looks like key=value (short key + =)
                i += 1
                while i < len(parts):
                    next_part = parts[i].strip()
                    # Check if this looks like a new key=value (short key, 1-4 chars, followed by =)
                    if re.match(r'^\w{1,4}=', next_part):
                        break
                    sw_value += "," + next_part
                    i += 1
                opts["sw"] = sw_value
            elif "=" in part:
                k, v = part.split("=", 1)
                k = k.strip()
                v = v.strip()
                if k in ("iswater", "wp", "ctg", "contiguous", "rl", "mb", "match_base", "nv", "no_valleys", "sa", "steepness_always", "f"):
                    opts[k] = v.lower() in ("1", "true", "yes")
                elif k in ("bs", "base_shape", "sw", "shape_weights"):
                    opts[k] = v
                else:
                    try:
                        opts[k] = float(v)
                    except ValueError:
                        opts[k] = v
            elif part == "f":
                opts["f"] = True
            i += 1
        
        return opts

    def _confirm(self):
        name = self.vars["name"].get().strip()
        if not name:
            messagebox.showerror("Error", "Zone name is required")
            return
        parts = []
        cd = self.vars["crater_depth"].get()
        if cd > 0:
            parts.append(f"c={cd:.2f}")
        hb = self.vars["height_bias"].get()
        if abs(hb) > 0.01:
            parts.append(f"b={hb:.2f}")
        mb = self.vars["moisture_bias"].get()
        if abs(mb) > 0.01:
            parts.append(f"m={mb:.2f}")
        st = self.vars["steepness"].get()
        if abs(st - 1.0) > 0.05:
            parts.append(f"s={st:.2f}")
        hm = self.vars["height_multiplier"].get()
        if abs(hm - 1.0) > 0.05:
            parts.append(f"h={hm:.2f}")
        rn = self.vars["roughness_noise"].get()
        if rn > 0.01:
            parts.append(f"r={rn:.2f}")
        ns = self.vars["noise_strength"].get()
        if abs(ns) > 0.01:
            parts.append(f"ns={ns:.2f}")
        smo = self.vars["smoothness"].get()
        if smo > 0.01:
            parts.append(f"smo={smo:.2f}")
        zns = self.vars["zone_noise_sigma"].get()
        if zns > 0.01:
            parts.append(f"zns={zns:.2f}")
        cwf = self.vars["crater_water_fill"].get()
        if cd > 0 and abs(cwf - 0.35) > 0.02:
            parts.append(f"cw={cwf:.2f}")
        cs_val = self.vars["crater_steepness"].get()
        if cd > 0 and abs(cs_val - 1.0) > 0.05:
            parts.append(f"cs={cs_val:.2f}")
        pk = self.vars["peak"].get()
        if abs(pk) > 0.01:
            parts.append(f"pk={pk:.2f}")
            psv = self.vars["peak_steepness"].get()
            if abs(psv - 1.0) > 0.05:
                parts.append(f"ps={psv:.2f}")
            pfv = self.vars["peak_flatness"].get()
            if pfv > 0.01:
                parts.append(f"pf={pfv:.2f}")
            prv = self.vars["peak_roundness"].get()
            if prv > 0.01:
                parts.append(f"pr={prv:.2f}")
            br = self.vars["base_radius"].get()
            if abs(br - 0.5) > 0.05:
                parts.append(f"br={br:.2f}")
            dw = self.vars["domain_warping"].get()
            if dw > 0.01:
                parts.append(f"dw={dw:.2f}")
            bs = self.vars["base_shape"].get()
            if bs != "circle":
                parts.append(f"bs={bs}")
            sw = self.vars["shape_weights"].get().strip()
            if sw:
                parts.append(f"sw={sw}")
            hc = self.vars["hill_count"].get()
            if hc != 1:
                parts.append(f"hc={hc}")
            ha_val = self.vars["hill_amplitude"].get()
            if abs(ha_val - 1.0) > 0.05:
                parts.append(f"ha={ha_val:.2f}")
        if self.vars["flatten"].get():
            parts.append("f")
        if self.vars["iswater"].get() and name.lower() not in ("water", "ocean", "sea", "lake", "lake2"):
            parts.append("iswater=1")
        if self.vars["water_paint_only"].get():
            parts.append("wp=1")
        swl = self.vars["swamp_water_level"].get()
        if abs(swl - 0.35) > 0.02:
            parts.append(f"swl={swl:.2f}")
        minh = self.vars["min_height"].get()
        if minh > 0.01:
            parts.append(f"minh={minh:.2f}")
        maxh = self.vars["max_height"].get()
        if maxh < 0.99:
            parts.append(f"maxh={maxh:.2f}")
        if self.vars["contiguous"].get():
            parts.append("ctg=1")
        if not self.vars["random_location"].get():
            parts.append("rl=0")
        ld = self.vars["lake_depth"].get()
        if ld > 0:
            parts.append(f"ld={ld:.2f}")
        ls = self.vars["lake_slope"].get()
        if ls > 0:
            parts.append(f"ls={ls:.2f}")
        lb = self.vars["lake_bed"].get()
        if lb > 0:
            parts.append(f"lb={lb:.2f}")
        le = self.vars["lake_edge"].get()
        if abs(le - 1.0) > 0.05:
            parts.append(f"le={le:.2f}")
        lr = self.vars["lake_radius"].get()
        if abs(lr - 1.0) > 0.05:
            parts.append(f"lr={lr:.2f}")
        ln = self.vars["lake_noise"].get()
        if ln > 0.001:
            parts.append(f"ln={ln:.3f}")
        cl = self.vars["clump_scale"].get()
        if abs(cl - 1.0) > 0.05:
            parts.append(f"cl={cl:.2f}")
        acs = self.vars["avg_clump_size"].get()
        if acs > 0.01:
            parts.append(f"acs={acs:.2f}")
        mcs = self.vars["min_clump_size"].get()
        if mcs > 0.01:
            parts.append(f"mcs={mcs:.2f}")
        fmi = self.vars["fm_intensity"].get()
        if abs(fmi) > 0.01:
            parts.append(f"fmi={fmi:.2f}")
            fms = self.vars["fm_scale"].get()
            if abs(fms - 2.0) > 0.05:
                parts.append(f"fms={fms:.2f}")
            fmb = self.vars["fm_bias"].get()
            if abs(fmb) > 0.01:
                parts.append(f"fmb={fmb:.2f}")
            if self.vars["fm_random"].get():
                parts.append("fmr=1")
        if self.vars["match_base"].get():
            parts.append("mb=1")
            mbs = self.vars["base_blend"].get()
            if abs(mbs - 5.0) > 0.1:
                parts.append(f"mbs={mbs:.2f}")
        eds = self.vars["drop_strength"].get()
        if abs(eds - 1.0) > 0.05:
            parts.append(f"eds={eds:.2f}")
        if self.vars["no_valleys"].get():
            parts.append("nv=1")
        if self.vars["force_full_percentage"].get():
            parts.append("ffp=1")
        if self.vars["steepness_always"].get():
            parts.append("sa=1")
        ms_val = self.vars["max_steepness"].get()
        if abs(ms_val - 1.0) > 0.02:
            parts.append(f"ms={ms_val:.2f}")
        ems_val = self.vars["edge_max_steepness"].get()
        if abs(ems_val - 1.0) > 0.02:
            parts.append(f"ems={ems_val:.2f}")
        self.result = (name, str(self.vars["pct"].get()), ",".join(parts))
        self._dialog.destroy()


class RoadNetworkDialog:
    def __init__(self, parent, title="Road Network", initial=None):
        self.result = None
        d = self._dialog = tk.Toplevel(parent)
        d.title(title)
        d.transient(parent)
        d.grab_set()
        _center(parent, d)

        self.vars = {
            "network": tk.IntVar(value=int(initial[0]) if initial else 1),
            "type": tk.StringVar(value=initial[1] if initial and len(initial) > 1 else "dirt"),
            "steep": tk.DoubleVar(value=float(initial[2]) if initial and len(initial) > 2 and initial[2] else 0.15),
            "width": tk.IntVar(value=int(initial[3]) if initial and len(initial) > 3 and initial[3] else 3),
            "flatten": tk.IntVar(value=int(initial[4]) if initial and len(initial) > 4 and initial[4] else 3),
            "smooth": tk.DoubleVar(value=float(initial[5]) if initial and len(initial) > 5 and initial[5] else 1.5),
            "twist": tk.DoubleVar(value=float(initial[6]) if initial and len(initial) > 6 and initial[6] else 0.0),
            "paint": tk.DoubleVar(value=float(initial[7]) if initial and len(initial) > 7 and initial[7] else 0.3),
            "no_water": tk.BooleanVar(value=(initial[8] == "1") if initial and len(initial) > 8 else False),
            "raise_terrain": tk.BooleanVar(value=(initial[9] == "1") if initial and len(initial) > 9 else False),
        }

        row = 0
        ttk.Label(d, text="Network #:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(d, from_=1, to=20, textvariable=self.vars["network"], width=6).grid(row=row, column=1, sticky="w", padx=5)
        ttk.Label(d, text="unique ID for grouping placements").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        ttk.Label(d, text="Road Type:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Combobox(d, textvariable=self.vars["type"], values=["dirt", "paved", "highway"],
                     width=12, state="readonly").grid(row=row, column=1, sticky="w", padx=5)
        row += 1

        ttk.Label(d, text="Max Steepness:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        sf = ttk.Frame(d)
        sf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(sf, from_=0.0, to=0.5, variable=self.vars["steep"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(sf, textvariable=self.vars["steep"], width=4).pack(side="left", padx=6)
        row += 1

        ttk.Label(d, text="Width:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(d, from_=1, to=10, textvariable=self.vars["width"], width=6).grid(row=row, column=1, sticky="w", padx=5)
        row += 1

        ttk.Label(d, text="Flatten Width:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(d, from_=1, to=10, textvariable=self.vars["flatten"], width=6).grid(row=row, column=1, sticky="w", padx=5)
        ttk.Label(d, text="side-to-side flat (cells)").grid(row=row, column=2, sticky="w")
        row += 1

        ttk.Label(d, text="Smoothness:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        smf = ttk.Frame(d)
        smf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(smf, from_=0.0, to=5.0, variable=self.vars["smooth"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(smf, textvariable=self.vars["smooth"], width=4).pack(side="left", padx=6)
        ttk.Label(smf, text="along-road smoothing").pack(side="left")
        row += 1

        ttk.Label(d, text="Twist:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        twf = ttk.Frame(d)
        twf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(twf, from_=0.0, to=1.0, variable=self.vars["twist"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(twf, textvariable=self.vars["twist"], width=4).pack(side="left", padx=6)
        ttk.Label(twf, text="0=straight").pack(side="left")
        row += 1

        ttk.Label(d, text="Paint:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        pf = ttk.Frame(d)
        pf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(pf, from_=0.0, to=1.0, variable=self.vars["paint"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(pf, textvariable=self.vars["paint"], width=4).pack(side="left", padx=6)
        ttk.Label(pf, text="0=terrain").pack(side="left")
        row += 1

        nwf = ttk.Frame(d)
        nwf.grid(row=row, column=0, columnspan=3, sticky="w", padx=10, pady=2)
        ttk.Checkbutton(nwf, text="Avoid water — don't paint or flatten roads in sea/water cells",
                        variable=self.vars["no_water"]).pack(side="left")
        row += 1

        ttk.Checkbutton(d, text="Raise terrain above water level",
                        variable=self.vars["raise_terrain"]).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=5, pady=4)
        row += 1

        btnf = ttk.Frame(d)
        btnf.grid(row=row, column=0, columnspan=3, pady=15)
        ttk.Button(btnf, text="OK", command=self._confirm).pack(side="left", padx=5)
        ttk.Button(btnf, text="Cancel", command=d.destroy).pack(side="left", padx=5)

        d.wait_window()

    def _confirm(self):
        net = self.vars["network"].get()
        ty = self.vars["type"].get()
        self.result = {
            "values": (str(net), ty,
                       f"{self.vars['steep'].get():.2f}",
                       str(self.vars["width"].get()),
                       str(self.vars["flatten"].get()),
                       f"{self.vars['smooth'].get():.2f}",
                       f"{self.vars['twist'].get():.2f}",
                       f"{self.vars['paint'].get():.2f}",
                       "1" if self.vars["no_water"].get() else "",
                       "1" if self.vars["raise_terrain"].get() else ""),
        }
        self._dialog.destroy()


class IndividualPlacementEditor:
    def __init__(self, parent, file_path=None):
        self.result = None
        self.file_path = file_path
        self.items = []
        self.orig_items = []
        d = self._dialog = tk.Toplevel(parent)
        d.title("Individual Placements")
        d.transient(parent)
        d.grab_set()
        d.geometry("700x500")
        _center(parent, d)

        cols = ("spec", "grid_x", "grid_z", "rotation", "scale", "fr", "fs", "world_x", "world_z")
        self.tree = ttk.Treeview(d, columns=cols, show="headings", height=15)
        for c, w in zip(cols, [220, 55, 55, 60, 55, 35, 60, 75, 75]):
            self.tree.heading(c, text=c.title())
            self.tree.column(c, width=w, anchor="center" if c != "spec" else "w")
        self.tree.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree.bind("<Double-1>", lambda e: self._edit_item())

        btnf = ttk.Frame(d)
        btnf.pack(fill="x", padx=6, pady=(0, 6))
        ttk.Button(btnf, text="Edit Selected", command=self._edit_item).pack(side="left", padx=2)
        ttk.Button(btnf, text="Save", command=self._save).pack(side="right", padx=2)
        ttk.Button(btnf, text="Cancel", command=d.destroy).pack(side="right", padx=2)

        self._refresh()
        d.wait_window()

    def _refresh(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        if self.file_path and os.path.exists(self.file_path):
            with open(self.file_path) as f:
                self.items = json.load(f)
            self.orig_items = [dict(i) for i in self.items]
            for item in self.items:
                self.tree.insert("", "end", values=(
                    item.get("spec", ""),
                    item.get("grid_x", ""),
                    item.get("grid_z", ""),
                    f"{item.get('rotation', 0):.1f}",
                    f"{item.get('scale', 1):.2f}",
                    item.get("fr", ""),
                    item.get("fs", ""),
                    f"{item.get('world_x', 0):.1f}",
                    f"{item.get('world_z', 0):.1f}",
                ))

    def _edit_item(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        item = self.items[idx]
        d = tk.Toplevel(self._dialog)
        d.title("Edit Placement")
        d.transient(self._dialog)
        d.grab_set()
        _center(self._dialog, d)
        vars = {
            "grid_x": tk.IntVar(value=item.get("grid_x", 0)),
            "grid_z": tk.IntVar(value=item.get("grid_z", 0)),
            "rotation": tk.DoubleVar(value=item.get("rotation", 0.0)),
            "scale": tk.DoubleVar(value=item.get("scale", 1.0)),
            "fr": tk.DoubleVar(value=float(item.get("fr", 0))),
            "fs": tk.StringVar(value=item.get("fs", "circle")),
        }
        row = 0
        ttk.Label(d, text="Grid X:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(d, from_=0, to=9999, textvariable=vars["grid_x"], width=8).grid(row=row, column=1, padx=5)
        row += 1
        ttk.Label(d, text="Grid Z:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(d, from_=0, to=9999, textvariable=vars["grid_z"], width=8).grid(row=row, column=1, padx=5)
        row += 1
        ttk.Label(d, text="Rotation:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        sf = ttk.Frame(d)
        sf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(sf, from_=0, to=360, variable=vars["rotation"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(sf, textvariable=vars["rotation"], width=5).pack(side="left", padx=6)
        ttk.Label(sf, text="deg").pack(side="left")
        row += 1
        ttk.Label(d, text="Scale:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        sf2 = ttk.Frame(d)
        sf2.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(sf2, from_=0.1, to=5.0, variable=vars["scale"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(sf2, textvariable=vars["scale"], width=4).pack(side="left", padx=6)
        row += 1
        ttk.Label(d, text="Foundation radius:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        frf = ttk.Frame(d)
        frf.grid(row=row, column=1, sticky="ew", padx=5)
        ttk.Scale(frf, from_=0, to=50, variable=vars["fr"],
                  orient="horizontal", length=200).pack(side="left")
        ttk.Label(frf, textvariable=vars["fr"], width=4).pack(side="left", padx=6)
        row += 1
        ttk.Label(d, text="Foundation shape:").grid(row=row, column=0, sticky="w", padx=5, pady=5)
        ttk.Combobox(d, textvariable=vars["fs"],
                     values=["circle", "square", "oval", "diamond"],
                     width=10, state="readonly").grid(row=row, column=1, sticky="w", padx=5)
        row += 1
        btnf = ttk.Frame(d)
        btnf.grid(row=row, column=0, columnspan=2, pady=10)
        def ok():
            item["grid_x"] = vars["grid_x"].get()
            item["grid_z"] = vars["grid_z"].get()
            item["rotation"] = vars["rotation"].get()
            item["scale"] = vars["scale"].get()
            fr = vars["fr"].get()
            if fr > 0:
                item["fr"] = int(fr)
                fs = vars["fs"].get().strip().lower()
                if fs and fs != "circle":
                    item["fs"] = fs
                else:
                    item.pop("fs", None)
            else:
                item.pop("fr", None)
                item.pop("fs", None)
            self.items[idx] = item
            self._refresh()
            d.destroy()
        ttk.Button(btnf, text="OK", command=ok).pack(side="left", padx=5)
        ttk.Button(btnf, text="Cancel", command=d.destroy).pack(side="left", padx=5)
        d.wait_window()

    def _save(self):
        if not self.file_path:
            return
        with open(self.file_path, "w") as f:
            json.dump(self.items, f, indent=2)
        messagebox.showinfo("Saved", f"Saved {len(self.items)} placements")
        self._dialog.destroy()


class LandscapeGeneratorGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Landscape Editor")
        self.root.geometry("740x640")
        self.root.minsize(640, 520)
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        wx = (sw - 740) // 2
        wy = (sh - 640) // 2
        self.root.geometry(f"+{wx}+{wy}")

        self.placements = []
        self.has_fixed_placements = False
        self.per_placements_path = None
        self.process = None
        self.project_path = None
        self.project_modified = False
        self._original_project_data = None
        self._zone_locks = set()

        self._vars()
        self._build_menu()
        self._build_ui()

        # Handle file/open command-line argument
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        if len(sys.argv) > 1:
            self.root.after(100, self._open_path, sys.argv[1])

    def _update_title(self):
        name = os.path.basename(self.project_path) if self.project_path else "untitled"
        marker = " *" if self.project_modified else ""
        self.root.title(f"Landscape Editor — {name}{marker}")

    def _mark_modified(self, *args):
        self.project_modified = True
        self._update_title()

    def _sync_elev_m_to_norm(self):
        """Sync meter elevation vars → normalized vars and vice versa."""
        _busy = [False]
        def _m_to_norm(m_var, norm_var):
            if _busy[0] or getattr(self, '_sync_disabled', False):
                return
            try:
                val = m_var.get()
            except tk.TclError:
                return
            _busy[0] = True
            norm_var.set(val / max(self.max_height.get(), 1))
            _busy[0] = False
        def _norm_to_m(norm_var, m_var):
            if _busy[0] or getattr(self, '_sync_disabled', False):
                return
            try:
                val = norm_var.get()
            except tk.TclError:
                return
            _busy[0] = True
            m_var.set(val * max(self.max_height.get(), 1))
            _busy[0] = False
        pairs = [
            (self.sea_level_m, self.sea_level),
            (self.water_level_m, self.water_level),
            (self.beach_level_m, self.beach_level),
            (self.green_level_m, self.green_level),
            (self.mountain_level_m, self.mountain_level),
            (self.snow_level_m, self.snow_level),
        ]
        for m_var, norm_var in pairs:
            m_var.trace_add("write", lambda *a, mv=m_var, nv=norm_var: _m_to_norm(mv, nv))
            norm_var.trace_add("write", lambda *a, mv=m_var, nv=norm_var: _norm_to_m(nv, mv))
        for m_var, norm_var in pairs:
            self.max_height.trace_add("write", lambda *a, mv=m_var, nv=norm_var: _norm_to_m(nv, mv))

    def _build_menu(self):
        mb = tk.Menu(self.root)
        fm = tk.Menu(mb, tearoff=0)
        fm.add_command(label="New", command=self._new_project, accelerator="Ctrl+N")
        fm.add_command(label="Open Project…", command=self._open_project, accelerator="Ctrl+O")
        fm.add_command(label="Open Directory…", command=self._open_directory, accelerator="Ctrl+D")
        fm.add_separator()
        fm.add_command(label="Save", command=self._save_project, accelerator="Ctrl+S")
        fm.add_command(label="Save As…", command=self._save_project_as, accelerator="Ctrl+Shift+S")
        fm.add_separator()
        fm.add_command(label="Import from Generator…", command=self._import_from_generator)
        mb.add_cascade(label="File", menu=fm)
        self.root.config(menu=mb)
        self.root.bind("<Control-n>", lambda e: self._new_project())
        self.root.bind("<Control-o>", lambda e: self._open_project())
        self.root.bind("<Control-d>", lambda e: self._open_directory())
        self.root.bind("<Control-s>", lambda e: self._save_project())
        self.root.bind("<Control-S>", lambda e: self._save_project_as())

    def _new_project(self):
        if self.project_modified:
            if not messagebox.askyesno("Unsaved Changes", "Discard unsaved changes?"):
                return
        self._reset_to_defaults()
        self.project_path = None
        self._original_project_data = None
        self.project_modified = False
        self._update_title()
        self._log("New project")

    def _vars(self):
        self.output_name = tk.StringVar(value="landscape")
        self.output_dir = tk.StringVar(value=os.getcwd())

        self.size_w = tk.IntVar(value=128)
        self.size_h = tk.IntVar(value=128)
        self.roughness = tk.IntVar(value=100)
        self.season = tk.StringVar(value="summer")
        self.sea_level = tk.DoubleVar(value=0.35)
        self.water_level = tk.DoubleVar(value=0.25)
        self.beach_level = tk.DoubleVar(value=0.38)
        self.green_level = tk.DoubleVar(value=0.55)
        self.snow_elevation = tk.DoubleVar(value=0.0)
        self.world_width = tk.DoubleVar(value=500.0)
        self.world_length = tk.DoubleVar(value=500.0)
        self.max_height = tk.DoubleVar(value=25.0)
        self.mountain_level = tk.DoubleVar(value=0.7)
        self.snow_level = tk.DoubleVar(value=0.85)
        mh = self.max_height.get()
        self.sea_level_m = tk.DoubleVar(value=self.sea_level.get() * mh)
        self.water_level_m = tk.DoubleVar(value=self.water_level.get() * mh)
        self.beach_level_m = tk.DoubleVar(value=self.beach_level.get() * mh)
        self.green_level_m = tk.DoubleVar(value=self.green_level.get() * mh)
        self.mountain_level_m = tk.DoubleVar(value=self.mountain_level.get() * mh)
        self.snow_level_m = tk.DoubleVar(value=self.snow_level.get() * mh)
        self._sync_elev_m_to_norm()
        self.thickness = tk.DoubleVar(value=5.0)
        self.density = tk.DoubleVar(value=0.1)
        self.seed = tk.IntVar(value=42)
        self.seed_off = tk.BooleanVar(value=True)
        self.preserve_zones = tk.BooleanVar(value=False)
        self.random_seed = tk.BooleanVar(value=False)
        self.smoothness = tk.DoubleVar(value=0.0)
        self.noise_randomize = tk.BooleanVar(value=False)
        self.noise_octaves = tk.IntVar(value=0)
        self.noise_persistence = tk.DoubleVar(value=0.34)
        self.noise_lacunarity = tk.DoubleVar(value=1.73)
        self.noise_base_freq = tk.DoubleVar(value=2.85)
        self.noise_jitter = tk.DoubleVar(value=0.08)
        self.noise_sigma = tk.DoubleVar(value=1.0)
        self.feature_intensity = tk.DoubleVar(value=1.0)
        self.feature_height = tk.DoubleVar(value=0.15)
        self.disable_features = tk.BooleanVar(value=True)
        self.base_radius = tk.DoubleVar(value=0.5)
        self.peak = tk.DoubleVar(value=0.0)
        self.peak_steepness = tk.DoubleVar(value=1.0)
        self.peak_flatness = tk.DoubleVar(value=0.0)
        self.peak_roundness = tk.DoubleVar(value=0.0)
        self.base_shape = tk.StringVar(value="circle")
        self.shape_weights = tk.StringVar(value="")
        self.moisture_scale = tk.DoubleVar(value=1.0)
        self.renormalize_after_zones = tk.BooleanVar(value=False)

        self.hill_count = tk.IntVar(value=1)
        self.hill_amplitude = tk.DoubleVar(value=1.0)
        self.domain_warping = tk.DoubleVar(value=0.0)
        self.zone_blend_radius = tk.DoubleVar(value=0.0)
        self.zone_edge_displacement = tk.DoubleVar(value=0.0)

        self.zone_spec = tk.StringVar()

        self.place_edge_var = tk.IntVar(value=0)
        self.place_min_dist_var = tk.IntVar(value=0)

        self.road_type = tk.StringVar(value="dirt")
        self.max_steepness = tk.DoubleVar(value=0.15)
        self.road_flatten = tk.IntVar(value=3)
        self.road_smoothness = tk.DoubleVar(value=1.5)
        self.road_twist = tk.DoubleVar(value=0.0)
        self.road_edge_blend = tk.DoubleVar(value=1.0)
        self.road_paint = tk.DoubleVar(value=1.0)

        self.export_mesh = tk.BooleanVar(value=True)
        self.layer_only = tk.BooleanVar(value=False)
        self.export_obj = tk.BooleanVar(value=False)

        self.terrain_preset_var = tk.StringVar(value="Default")
        self.terrain_preset_var.trace_add("write", lambda *a: self._apply_terrain_preset())

    def _build_ui(self):
        root = self.root

        # ── Output frame ──
        of = ttk.LabelFrame(root, text="Output", padding=6)
        of.pack(fill="x", padx=6, pady=(6, 2))

        ttk.Label(of, text="File name:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(of, textvariable=self.output_name, width=28).grid(row=0, column=1, sticky="ew")
        ttk.Label(of, text=".glb").grid(row=0, column=2, padx=(2, 8))

        ttk.Label(of, text="Directory:").grid(row=1, column=0, sticky="w", padx=(0, 4), pady=(4, 0))
        e = ttk.Entry(of, textvariable=self.output_dir, width=50)
        e.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        ttk.Button(of, text="Browse…", command=self._browse_out).grid(row=1, column=2, padx=(6, 0), pady=(4, 0))
        of.columnconfigure(1, weight=1)

        # ── Draggable sash ──
        pw = ttk.PanedWindow(root, orient="vertical")
        pw.pack(fill="both", expand=True, padx=6, pady=0)

        # ── Notebook (top pane) ──
        nb = ttk.Notebook(pw)

        self._tab_terrain(nb)
        self._tab_zones(nb)
        self._tab_placements(nb)
        self._tab_roads(nb)
        self._tab_options(nb)

        pw.add(nb, weight=1)

        # ── Bottom: progress + log + buttons ──
        bf = ttk.Frame(pw)
        pw.add(bf, weight=0)

        self.progress = ttk.Progressbar(bf, mode="indeterminate")
        self.progress.pack(fill="x")

        self.log = scrolledtext.ScrolledText(bf, height=8, state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, pady=4)

        btn_bar = ttk.Frame(bf)
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="Generate", command=self._generate).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Open Output", command=self._open_out).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Clear Log", command=self._clear_log).pack(side="left", padx=2)

    def _scrollable_tab(self, nb, text):
        outer = ttk.Frame(nb)
        nb.add(outer, text=text)
        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind("<Enter>", lambda _: canvas.bind_all("<MouseWheel>", _on_mousewheel, add="+"))
        canvas.bind("<Leave>", lambda _: canvas.unbind_all("<MouseWheel>"))
        outer.bind("<Destroy>", lambda _: canvas.unbind_all("<MouseWheel>"))
        return inner

    # ── Terrain presets ──
    TERRAIN_PRESETS = {
        "Default":       {"roughness":30,"seed":42,"octaves":4,"persist":0.34,"lacun":1.73,"freq":2.85,"jitter":0.08,"sigma":1.0,"sea":0.35,"wl":0.25,"beach":0.38,"green":0.55,"smooth":0},
        "Flat Plains":   {"roughness":10,"seed":42,"octaves":3,"persist":0.20,"lacun":1.40,"freq":1.50,"jitter":0.04,"sigma":2.0,"sea":0.30,"wl":0.20,"beach":0.35,"green":0.50,"smooth":2},
        "Rolling Hills": {"roughness":40,"seed":42,"octaves":5,"persist":0.35,"lacun":1.80,"freq":3.00,"jitter":0.08,"sigma":1.0,"sea":0.35,"wl":0.25,"beach":0.38,"green":0.55,"smooth":0},
        "Mountainous":   {"roughness":70,"seed":42,"octaves":7,"persist":0.50,"lacun":2.50,"freq":4.00,"jitter":0.12,"sigma":0.5,"sea":0.30,"wl":0.20,"beach":0.32,"green":0.60,"smooth":0},
        "Lake District": {"roughness":20,"seed":42,"octaves":4,"persist":0.30,"lacun":1.60,"freq":2.50,"jitter":0.06,"sigma":1.5,"sea":0.40,"wl":0.30,"beach":0.40,"green":0.55,"smooth":1},
        "Hills Only":    {"roughness":0,"seed":42,"octaves":0,"persist":0.20,"lacun":1.40,"freq":1.50,"jitter":0.0,"sigma":0.0,"sea":0.35,"wl":0.25,"beach":0.38,"green":0.55,"smooth":0},
        "Tall Hill":     {"roughness":0,"seed":42,"octaves":0,"persist":0.20,"lacun":1.40,"freq":1.50,"jitter":0.0,"sigma":0.0,"sea":0.35,"wl":0.25,"beach":0.38,"green":0.55,"smooth":0},
    }

    def _apply_terrain_preset(self, event=None):
        key = self.terrain_preset_var.get()
        if key not in self.TERRAIN_PRESETS:
            return
        p = self.TERRAIN_PRESETS[key]
        # Temporarily disable elevation sync to avoid intermediate value errors
        self._sync_disabled = True
        try:
            self.roughness.set(p["roughness"])
            self.seed.set(p["seed"])
            self.noise_octaves.set(p["octaves"])
            self.noise_persistence.set(p["persist"])
            self.noise_lacunarity.set(p["lacun"])
            self.noise_base_freq.set(p["freq"])
            self.noise_jitter.set(p["jitter"])
            self.noise_sigma.set(p["sigma"])
            self.sea_level.set(p["sea"])
            self.water_level.set(p["wl"])
            self.beach_level.set(p["beach"])
            self.green_level.set(p["green"])
            self.smoothness.set(p["smooth"])
        finally:
            self._sync_disabled = False
        if key == "Tall Hill":
            self._setup_tall_hill_zone()

    def _setup_tall_hill_zone(self):
        """Configure a single zone with tall hill spanning all elevation bands."""
        # Clear existing zones
        for item in self.zone_tree.get_children():
            self.zone_tree.delete(item)
        # Add one zone covering 100% with tall hill spanning all bands
        # height_bias=-0.3 lowers base to ~0.2 (water/beach)
        # peak=1.2 + hill_amplitude=2.0 pushes top to >1.0 (snow)
        opts = "b=-0.3,pk=1.2,ha=2.0,ps=1.5,br=0.3,bs=circle,hc=1"
        self.zone_tree.insert("", "end", values=("TallHill", "100", opts))

    # ── Tab: Terrain ──
    def _tab_terrain(self, nb):
        f = self._scrollable_tab(nb, "Terrain")
        f.configure(padding=12)

        # ── Terrain Preset ──
        pf = ttk.Frame(f)
        pf.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(pf, text="Terrain Preset:").pack(side="left")
        ttk.Combobox(pf, textvariable=self.terrain_preset_var,
                     values=list(self.TERRAIN_PRESETS.keys()),
                     width=16, state="readonly").pack(side="left", padx=6)
        ttk.Label(pf, text="sets noise, water & seed defaults").pack(side="left", padx=4)

        # Track outer frame rows
        outer_row = 1

        # ── Mesh Settings ──
        mf = ttk.LabelFrame(f, text="Mesh Settings", padding=8)
        mf.grid(row=outer_row, column=0, columnspan=2, sticky="ew")
        mf.columnconfigure(1, weight=1)
        outer_row += 1
        w = {}

        def row(label, widget_builder):
            r = len(w)
            ttk.Label(mf, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            wgt = widget_builder(mf, r)
            w[label] = wgt
            return wgt

        def _size_row(p, r):
            sf = ttk.Frame(p)
            sf.grid(row=r, column=1, sticky="w")
            ttk.Entry(sf, textvariable=self.size_w, width=6).pack(side="left")
            ttk.Label(sf, text="\u00d7").pack(side="left", padx=4)
            ttk.Entry(sf, textvariable=self.size_h, width=6).pack(side="left")
            ttk.Label(sf, text="cells (grid resolution)").pack(side="left", padx=6)
        row("Grid Size (W\u00d7H):", _size_row)

        def _rough(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="ew")
            ttk.Scale(rf, from_=0, to=100, variable=self.roughness, orient="horizontal",
                      length=220).pack(side="left")
            ttk.Label(rf, textvariable=self.roughness, width=3).pack(side="left", padx=6)
            ttk.Label(rf, text="0=flat 100=rugged").pack(side="left")
        row("Roughness:", _rough)

        row("Season:", lambda p, r: ttk.Combobox(p, textvariable=self.season,
                                                  values=["spring", "summer", "fall", "winter"],
                                                  width=10, state="readonly").grid(row=r, column=1, sticky="w"))
        def _ws_row(p, r):
            wsf = ttk.Frame(p)
            wsf.grid(row=r, column=1, sticky="w")
            ttk.Entry(wsf, textvariable=self.world_width, width=8).pack(side="left")
            ttk.Label(wsf, text="\u00d7").pack(side="left", padx=4)
            ttk.Entry(wsf, textvariable=self.world_length, width=8).pack(side="left")
            ttk.Label(wsf, text="m (real-world size)").pack(side="left", padx=(4, 0))
        row("World Size (W\u00d7L m):", _ws_row)
        def _mh_row(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="w")
            ttk.Entry(rf, textvariable=self.max_height, width=8).pack(side="left")
            ttk.Label(rf, text="max elevation").pack(side="left", padx=6)
        row("Max Height (m):", _mh_row)
        def _bt_row(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="w")
            ttk.Entry(rf, textvariable=self.thickness, width=8).pack(side="left")
            ttk.Label(rf, text="solid base depth below terrain").pack(side="left", padx=6)
        row("Base Thickness (m):", _bt_row)
        def _fd_row(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="w")
            ttk.Entry(rf, textvariable=self.density, width=8).pack(side="left")
            ttk.Label(rf, text="0-1 (feature frequency)").pack(side="left", padx=6)
        row("Feature Density:", _fd_row)
        def _seed_row(p, r):
            sf = ttk.Frame(p)
            sf.grid(row=r, column=1, sticky="w")
            ttk.Entry(sf, textvariable=self.seed, width=8).pack(side="left")
            ttk.Checkbutton(sf, text="Off", variable=self.seed_off).pack(side="left", padx=(8, 0))
            ttk.Checkbutton(sf, text="Random", variable=self.random_seed).pack(side="left", padx=(4, 0))
            ttk.Checkbutton(sf, text="+Noise", variable=self.noise_randomize).pack(side="left", padx=(4, 0))
        row("Seed:", _seed_row)

        def _dm(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="ew")
            ttk.Scale(rf, from_=0.0, to=1.0, variable=self.domain_warping, orient="horizontal",
                      length=220).pack(side="left")
            ttk.Label(rf, textvariable=self.domain_warping, width=4).pack(side="left", padx=6)
            ttk.Label(rf, text="0=none 1=max warping").pack(side="left")
        row("Domain Warping:", _dm)

        def _rn(p, r):
            ttk.Checkbutton(p, text="Renormalize height after zones/hills",
                           variable=self.renormalize_after_zones).grid(row=r, column=1, sticky="w")
        row("Post-Zone Renormalize:", _rn)

        def _zb(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="ew")
            ttk.Scale(rf, from_=0, to=100, variable=self.zone_blend_radius,
                      orient="horizontal", length=220).pack(side="left")
            ttk.Label(rf, textvariable=self.zone_blend_radius, width=3).pack(side="left", padx=6)
            ttk.Label(rf, text="px inter-zone blend (0=off)").pack(side="left")
        row("Zone Blend Radius:", _zb)

        # ── Noise Parameters ──
        nf = ttk.LabelFrame(f, text="Noise Parameters", padding=8)
        nf.grid(row=outer_row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        outer_row += 1
        nr = 0
        ttk.Label(nf, text="Octaves:").grid(row=nr, column=0, sticky="w", padx=(0, 8))
        ttk.Spinbox(nf, from_=0, to=12, textvariable=self.noise_octaves, width=6).grid(row=nr, column=1, sticky="w")
        ttk.Label(nf, text="more = finer detail").grid(row=nr, column=2, sticky="w", padx=6)
        nr += 1
        ttk.Label(nf, text="Persistence:").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        pf = ttk.Frame(nf)
        pf.grid(row=nr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(pf, from_=0.0, to=1.0, variable=self.noise_persistence, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Label(pf, textvariable=self.noise_persistence, width=4).pack(side="left", padx=4)
        ttk.Label(pf, text="amplitude decay per octave").pack(side="left", padx=4)
        nr += 1
        ttk.Label(nf, text="Lacunarity:").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        lf = ttk.Frame(nf)
        lf.grid(row=nr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(lf, from_=1.0, to=4.0, variable=self.noise_lacunarity, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Label(lf, textvariable=self.noise_lacunarity, width=4).pack(side="left", padx=4)
        ttk.Label(lf, text="frequency multiplier per octave").pack(side="left", padx=4)
        nr += 1
        ttk.Label(nf, text="Base Freq:").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        bf = ttk.Frame(nf)
        bf.grid(row=nr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(bf, from_=0.5, to=10.0, variable=self.noise_base_freq, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Label(bf, textvariable=self.noise_base_freq, width=4).pack(side="left", padx=4)
        ttk.Label(bf, text="initial noise frequency").pack(side="left", padx=4)
        nr += 1
        ttk.Label(nf, text="Jitter:").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        jf = ttk.Frame(nf)
        jf.grid(row=nr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(jf, from_=0.0, to=0.5, variable=self.noise_jitter, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Label(jf, textvariable=self.noise_jitter, width=4).pack(side="left", padx=4)
        ttk.Label(jf, text="per-octave gaussian noise").pack(side="left", padx=4)
        nr += 1
        ttk.Label(nf, text="Noise Sigma:").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        nsf = ttk.Frame(nf)
        nsf.grid(row=nr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(nsf, from_=0.0, to=5.0, variable=self.noise_sigma, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Label(nsf, textvariable=self.noise_sigma, width=4).pack(side="left", padx=4)
        ttk.Label(nsf, text="gaussian blur on raw noise").pack(side="left", padx=4)
        nr += 1
        nf.columnconfigure(1, weight=1)

        # ── Elevation Bands ──
        ebf = ttk.LabelFrame(f, text="Elevation Bands (normalized / meters)", padding=8)
        ebf.grid(row=outer_row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ebf.columnconfigure(1, weight=1)
        ebr = 0

        def e(parent, var):
            """Entry that updates var on every keystroke for live sync."""
            ent = ttk.Entry(parent, textvariable=var, width=6)
            def _on_key(_e, v=var):
                try:
                    v.get()
                    v.set(v.get())
                except tk.TclError:
                    pass
            ent.bind("<KeyRelease>", _on_key)
            return ent

        ttk.Label(ebf, text="Sea Level:").grid(row=ebr, column=0, sticky="w", padx=(0, 8))
        slf = ttk.Frame(ebf)
        slf.grid(row=ebr, column=1, sticky="w")
        e(slf, self.sea_level).pack(side="left")
        ttk.Label(slf, text="norm").pack(side="left", padx=2)
        e(slf, self.sea_level_m).pack(side="left", padx=(6, 0))
        ttk.Label(slf, text="m").pack(side="left", padx=2)
        ttk.Label(slf, text="(cutoff deep sea / water)").pack(side="left", padx=6)
        ebr += 1

        ttk.Label(ebf, text="Water Level:").grid(row=ebr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        wlf = ttk.Frame(ebf)
        wlf.grid(row=ebr, column=1, sticky="w", pady=(4, 0))
        e(wlf, self.water_level).pack(side="left")
        ttk.Label(wlf, text="norm").pack(side="left", padx=2)
        e(wlf, self.water_level_m).pack(side="left", padx=(6, 0))
        ttk.Label(wlf, text="m").pack(side="left", padx=2)
        ttk.Label(wlf, text="(water depth lower bound)").pack(side="left", padx=6)
        ebr += 1

        ttk.Label(ebf, text="Beach Level:").grid(row=ebr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        bmf = ttk.Frame(ebf)
        bmf.grid(row=ebr, column=1, sticky="w", pady=(4, 0))
        e(bmf, self.beach_level).pack(side="left")
        ttk.Label(bmf, text="norm").pack(side="left", padx=2)
        e(bmf, self.beach_level_m).pack(side="left", padx=(6, 0))
        ttk.Label(bmf, text="m").pack(side="left", padx=2)
        ttk.Label(bmf, text="(water → beach / beach start)").pack(side="left", padx=6)
        ebr += 1

        ttk.Label(ebf, text="Green Level:").grid(row=ebr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        glf = ttk.Frame(ebf)
        glf.grid(row=ebr, column=1, sticky="ew", pady=(4, 0))
        e(glf, self.green_level).pack(side="left")
        ttk.Label(glf, text="norm").pack(side="left", padx=2)
        e(glf, self.green_level_m).pack(side="left", padx=(6, 0))
        ttk.Label(glf, text="m").pack(side="left", padx=2)
        ttk.Label(glf, text="(beach → green / vegetation start)").pack(side="left", padx=6)
        ebr += 1

        ttk.Label(ebf, text="Mountain Level:").grid(row=ebr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        mlf = ttk.Frame(ebf)
        mlf.grid(row=ebr, column=1, sticky="ew", pady=(4, 0))
        e(mlf, self.mountain_level).pack(side="left")
        ttk.Label(mlf, text="norm").pack(side="left", padx=2)
        e(mlf, self.mountain_level_m).pack(side="left", padx=(6, 0))
        ttk.Label(mlf, text="m").pack(side="left", padx=2)
        ttk.Label(mlf, text="(green → mountain transition)").pack(side="left", padx=6)
        ebr += 1

        ttk.Label(ebf, text="Snow Level:").grid(row=ebr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        sl2f = ttk.Frame(ebf)
        sl2f.grid(row=ebr, column=1, sticky="ew", pady=(4, 0))
        e(sl2f, self.snow_level).pack(side="left")
        ttk.Label(sl2f, text="norm").pack(side="left", padx=2)
        e(sl2f, self.snow_level_m).pack(side="left", padx=(6, 0))
        ttk.Label(sl2f, text="m").pack(side="left", padx=2)
        ttk.Label(sl2f, text="(mountain → snow transition)").pack(side="left", padx=6)
        ttk.Label(sl2f, textvariable=self.snow_level, width=4).pack(side="left", padx=6)
        ttk.Label(sl2f, text="mountain → snow transition").pack(side="left")
        ebr += 1

        ttk.Label(ebf, text="Snow Elevation:").grid(row=ebr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        sef = ttk.Frame(ebf)
        sef.grid(row=ebr, column=1, sticky="w", pady=(4, 0))
        ttk.Entry(sef, textvariable=self.snow_elevation, width=8).pack(side="left")
        ttk.Label(sef, text="m above sea level (overrides % threshold)").pack(side="left", padx=6)

        # Color legend
        clf = ttk.Frame(ebf)
        clf.grid(row=ebr + 1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        colors = [
            ("Sea",       "#1A3D6B", "deep blue"),
            ("Water",     "#4A8FC4", "blue"),
            ("Beach",     "#D9B382", "tan"),
            ("Greenland", "#2D5A27", "green"),
            ("Rock",      "#6F6F6F", "gray"),
            ("Snow",      "#FFFFFF", "white"),
            ("Swamp W",   "#3B5E6E", "murky blue"),
            ("Swamp L",   "#7A6B3A", "brownish green"),
        ]
        for i, (label, code, desc) in enumerate(colors):
            lbl = ttk.Label(clf, text=f"{code}  {label}")
            lbl.pack(side="left", padx=(0, 10))
            if i < len(colors) - 1:
                ttk.Label(clf, text="→").pack(side="left", padx=(0, 10))

        # ── Hill Settings ──
        hf = ttk.LabelFrame(f, text="Hill Settings", padding=8)
        hf.grid(row=len(w) + 3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        hf.columnconfigure(1, weight=1)

        hr = 0
        ttk.Label(hf, text="Hill Amplitude:").grid(row=hr, column=0, sticky="w", padx=(0, 8))
        haf = ttk.Frame(hf)
        haf.grid(row=hr, column=1, sticky="ew")
        ttk.Scale(haf, from_=0.0, to=3.0, variable=self.hill_amplitude, orient="horizontal",
                  length=220).pack(side="left")
        ttk.Label(haf, textvariable=self.hill_amplitude, width=3).pack(side="left", padx=6)
        ttk.Label(haf, text="0-3 (height boost)").pack(side="left")
        hr += 1

        ttk.Label(hf, text="Base Width:").grid(row=hr, column=0, sticky="w", padx=(0, 8))
        brf = ttk.Frame(hf)
        brf.grid(row=hr, column=1, sticky="ew")
        ttk.Scale(brf, from_=0.1, to=1.0, variable=self.base_radius, orient="horizontal",
                  length=220).pack(side="left")
        ttk.Label(brf, textvariable=self.base_radius, width=3).pack(side="left", padx=6)
        ttk.Label(brf, text="0.1-1.0 (hill footprint)").pack(side="left")
        hr += 1

        ttk.Label(hf, text="Peak Size:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        pkf = ttk.Frame(hf)
        pkf.grid(row=hr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(pkf, from_=-2.0, to=2.0, variable=self.peak, orient="horizontal",
                  length=160).pack(side="left")
        ttk.Label(pkf, textvariable=self.peak, width=4).pack(side="left", padx=4)
        ttk.Combobox(pkf, textvariable=self.peak,
                     values=[-2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0],
                     width=5, state="readonly").pack(side="left", padx=4)
        ttk.Label(pkf, text="-2=valley 0=off 2=peak").pack(side="left")
        hr += 1

        ttk.Label(hf, text="Peak Steepness:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        psf = ttk.Frame(hf)
        psf.grid(row=hr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(psf, from_=0.5, to=3.0, variable=self.peak_steepness, orient="horizontal",
                  length=220).pack(side="left")
        ttk.Label(psf, textvariable=self.peak_steepness, width=3).pack(side="left", padx=6)
        ttk.Label(psf, text="<1=gentle >1=steep").pack(side="left")
        hr += 1

        ttk.Label(hf, text="Peak Flatness:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        pff = ttk.Frame(hf)
        pff.grid(row=hr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(pff, from_=0.0, to=1.0, variable=self.peak_flatness, orient="horizontal",
                  length=220).pack(side="left")
        ttk.Label(pff, textvariable=self.peak_flatness, width=3).pack(side="left", padx=6)
        ttk.Label(pff, text="0=sharp peak 1=flat top").pack(side="left")
        hr += 1

        ttk.Label(hf, text="Peak Roundness:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        prf = ttk.Frame(hf)
        prf.grid(row=hr, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(prf, from_=0.0, to=3.0, variable=self.peak_roundness, orient="horizontal",
                  length=220).pack(side="left")
        ttk.Label(prf, textvariable=self.peak_roundness, width=3).pack(side="left", padx=6)
        ttk.Label(prf, text="0=sharp 1=hemisphere 3=smooth dome").pack(side="left")
        hr += 1

        ttk.Label(hf, text="Base Shape:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        ttk.Combobox(hf, textvariable=self.base_shape,
                     values=["circle", "oval", "square", "diamond"],
                     width=12, state="readonly").grid(row=hr, column=1, sticky="w", pady=(4, 0))
        hr += 1

        ttk.Label(hf, text="Shape Mix:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        ttk.Entry(hf, textvariable=self.shape_weights, width=30).grid(row=hr, column=1, sticky="w", pady=(4, 0))
        ttk.Label(hf, text="e.g. circle:50,oval:30,square:20").grid(
            row=hr + 1, column=1, sticky="w", padx=(0, 8))
        hr += 2

        ttk.Label(hf, text="Hills per Zone:").grid(row=hr, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        ttk.Spinbox(hf, from_=0, to=20, textvariable=self.hill_count, width=6).grid(
            row=hr, column=1, sticky="w", pady=(4, 0))
        hr += 1

        # ── Features ──
        ff = ttk.LabelFrame(f, text="Global Feature Masks (Voronoi patches across whole map)", padding=8)
        ff.grid(row=len(w) + 4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Checkbutton(ff, text="Disable global feature masks", variable=self.disable_features).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=(0, 8))
        ttk.Label(ff, text="Global Feature Intensity:").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        fif = ttk.Frame(ff)
        fif.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(fif, from_=-2.0, to=2.0, variable=self.feature_intensity, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Entry(fif, textvariable=self.feature_intensity, width=6).pack(side="left", padx=4)
        ttk.Label(fif, text="-2=max craters  0=off  1=normal  2=max bumps").pack(side="left", padx=4)
        ttk.Label(ff, text="Feature Density:").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        fdf = ttk.Frame(ff)
        fdf.grid(row=2, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(fdf, from_=0.0, to=1.0, variable=self.density, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Entry(fdf, textvariable=self.density, width=6).pack(side="left", padx=4)
        ttk.Label(fdf, text="0=none  0.1=normal  1=max").pack(side="left", padx=4)
        ttk.Label(ff, text="Feature Height (max %):").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=(4, 0))
        fhf = ttk.Frame(ff)
        fhf.grid(row=3, column=1, sticky="ew", pady=(4, 0))
        ttk.Scale(fhf, from_=0.01, to=1.0, variable=self.feature_height, orient="horizontal",
                  length=180).pack(side="left")
        ttk.Entry(fhf, textvariable=self.feature_height, width=6).pack(side="left", padx=4)
        ttk.Label(fhf, text="0.01=flat  0.15=normal  1.0=max").pack(side="left", padx=4)
        ff.columnconfigure(1, weight=1)

        f.columnconfigure(1, weight=1)

    # ── Tab: Zones ──
    def _tab_zones(self, nb):
        f = self._scrollable_tab(nb, "Zones")
        f.configure(padding=12)

        topf = ttk.Frame(f)
        topf.pack(fill="x")
        ttk.Label(topf, text="Zone list:").pack(side="left")

        self.zone_tree = ttk.Treeview(f, columns=("name", "pct", "options"), show="headings", height=6)
        self.zone_tree.heading("name", text="Name")
        self.zone_tree.heading("pct", text="%")
        self.zone_tree.heading("options", text="Options")
        self.zone_tree.column("name", width=100)
        self.zone_tree.column("pct", width=50, anchor="center")
        self.zone_tree.column("options", width=280)
        self.zone_tree.pack(fill="x", pady=4)

        btnf = ttk.Frame(f)
        btnf.pack(fill="x")
        ttk.Button(btnf, text="Add Zone", command=self._add_zone).pack(side="left", padx=2)
        ttk.Button(btnf, text="Edit Zone", command=self._edit_zone).pack(side="left", padx=2)
        ttk.Button(btnf, text="Remove Zone", command=self._remove_zone).pack(side="left", padx=2)
        self.lock_btn = ttk.Button(btnf, text="Unlock All", command=self._unlock_all_zones)
        self.lock_btn.pack(side="right", padx=2)

        self.zone_status = ttk.Label(f, text="No zones")
        self.zone_status.pack(anchor="w", pady=(4, 0))

        ttk.Separator(f, orient="horizontal").pack(fill="x", pady=6)

        bf = ttk.LabelFrame(f, text="Zone Blending", padding=6)
        bf.pack(fill="x", pady=4)

        def _zbr(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="ew")
            ttk.Scale(rf, from_=0, to=100, variable=self.zone_blend_radius, orient="horizontal",
                      length=220).pack(side="left")
            ttk.Label(rf, textvariable=self.zone_blend_radius, width=3).pack(side="left", padx=6)
            ttk.Label(rf, text="px inter-zone blend (0=off)").pack(side="left")
        
        def _zed(p, r):
            rf = ttk.Frame(p)
            rf.grid(row=r, column=1, sticky="ew")
            ttk.Scale(rf, from_=0.0, to=1.0, variable=self.zone_edge_displacement, orient="horizontal",
                      length=220).pack(side="left")
            ttk.Label(rf, textvariable=self.zone_edge_displacement, width=4).pack(side="left", padx=6)
            ttk.Label(rf, text="mesh point offset at zone edges (0=off, 1=max)").pack(side="left")
        
        ttk.Label(bf, text="Zone Blend Radius:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        _zbr(bf, 0)
        ttk.Label(bf, text="Zone Edge Displacement:").grid(row=1, column=0, sticky="w", padx=(0, 8))
        _zed(bf, 1)

        bf.columnconfigure(1, weight=1)

        bf2 = ttk.LabelFrame(f, text="Biome Settings", padding=6)
        bf2.pack(fill="x")

        ttk.Label(bf2, text="Moisture Scale:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        sf = ttk.Frame(bf2)
        sf.grid(row=0, column=1, sticky="ew")
        ttk.Scale(sf, from_=0.0, to=2.0, variable=self.moisture_scale, orient="horizontal",
                  length=220).pack(side="left")
        ttk.Label(sf, textvariable=self.moisture_scale, width=4).pack(side="left", padx=6)
        ttk.Label(sf, text="greenery intensity").pack(side="left")

        bf2.columnconfigure(1, weight=1)

    def _zone_spec(self) -> str:
        """Build zone spec string from the zone_tree."""
        items = []
        for item_id in self.zone_tree.get_children():
            vals = self.zone_tree.item(item_id, "values")
            name, pct, opts = vals[0], vals[1], vals[2]
            if opts.strip():
                items.append(f"{name}:{pct}:{opts}")
            else:
                items.append(f"{name}:{pct}")
        return ",".join(items)

    def _zone_status_update(self):
        spec = self._zone_spec()
        if not spec:
            self.zone_status.config(text="No zones", foreground="gray")
            return
        try:
            from terrain.params import ZoneLayout
            zl = ZoneLayout.parse(spec)
            parts = [f"{z.name}={z.pct}%" for z in zl.zones]
            total = sum(z.pct for z in zl.zones)
            msg = ", ".join(parts) + f"  (total {total}%)"
            fg = "green" if abs(total - 100) < 0.1 else "orange"
            self.zone_status.config(text=msg, foreground=fg)
        except Exception as e:
            self.zone_status.config(text=f"Parse error: {e}", foreground="red")

    def _add_zone(self):
        d = ZoneDialog(self.root, "Add Zone", main_gui=self)
        if d.result:
            self.zone_tree.insert("", "end", values=d.result)
            self._zone_status_update()

    def _edit_zone(self):
        sel = self.zone_tree.selection()
        if not sel:
            return
        if sel[0] in self._zone_locks:
            messagebox.showwarning("Locked", "This zone is locked and cannot be edited")
            return
        d = ZoneDialog(self.root, "Edit Zone", initial=self.zone_tree.item(sel[0], "values"), main_gui=self)
        if d.result:
            self.zone_tree.item(sel[0], values=d.result)
            self._zone_status_update()

    def _remove_zone(self):
        sel = self.zone_tree.selection()
        if not sel:
            return
        self.zone_tree.delete(sel[0])
        self._zone_status_update()

    def _unlock_all_zones(self):
        for item_id in self._zone_locks:
            self.zone_tree.set(item_id, "lock", "")
        self._zone_locks.clear()
        self.project_modified = True
        self._update_title()

    # ── Tab: Placements ──
    def _tab_placements(self, nb):
        f = self._scrollable_tab(nb, "Placements")
        f.configure(padding=12)

        cols = ("model", "count", "target", "exclude", "minh", "maxh", "mind", "maxd", "edge", "scale", "bands", "road", "rn")
        self.place_tree = ttk.Treeview(f, columns=cols, show="headings", height=6)
        for c, w in zip(cols, [200, 50, 90, 90, 50, 50, 50, 50, 50, 55, 60, 45, 35]):
            self.place_tree.heading(c, text=c.title())
            self.place_tree.column(c, width=w, anchor="center" if c != "model" else "w")
        self.place_tree.pack(fill="x", pady=(0, 4))
        self.place_tree.bind("<Double-1>", lambda e: self._edit_place())

        btnf = ttk.Frame(f)
        btnf.pack(fill="x")
        ttk.Button(btnf, text="Add", command=self._add_place).pack(side="left", padx=2)
        ttk.Button(btnf, text="Edit", command=self._edit_place).pack(side="left", padx=2)
        ttk.Button(btnf, text="Remove", command=self._remove_place).pack(side="left", padx=2)
        ttk.Separator(btnf, orient="vertical").pack(side="left", fill="y", padx=6, pady=2)
        ttk.Button(btnf, text="Import Model…", command=self._import_model).pack(side="left", padx=2)
        ttk.Button(btnf, text="Export Model…", command=self._export_model).pack(side="left", padx=2)
        ttk.Checkbutton(btnf, text="Preserve Zones", variable=self.preserve_zones).pack(side="left", padx=6)

        self.place_status = ttk.Label(f, text="No placements")
        self.place_status.pack(anchor="w", pady=(4, 0))

        gf = ttk.LabelFrame(f, text="Global Placement Defaults", padding=6)
        gf.pack(fill="x", pady=(8, 0))
        ttk.Label(gf, text="Min distance from terrain edge (cells):").pack(anchor="w")
        esf = ttk.Frame(gf)
        esf.pack(fill="x", pady=(4, 0))
        ttk.Scale(esf, from_=0, to=50, variable=self.place_edge_var,
                  orient="horizontal", length=300).pack(side="left")
        ttk.Label(esf, textvariable=self.place_edge_var, width=3).pack(side="left", padx=6)
        ttk.Label(esf, text="0=off").pack(side="left")
        ttk.Label(gf, text="Min distance between placements (cells):").pack(anchor="w", pady=(8, 0))
        msf = ttk.Frame(gf)
        msf.pack(fill="x", pady=(4, 0))
        ttk.Scale(msf, from_=0, to=100, variable=self.place_min_dist_var,
                  orient="horizontal", length=300).pack(side="left")
        ttk.Label(msf, textvariable=self.place_min_dist_var, width=3).pack(side="left", padx=6)
        ttk.Label(msf, text="0=off").pack(side="left")

    def _add_place(self):
        zone_names = [self.zone_tree.item(c, "values")[0] for c in self.zone_tree.get_children()]
        d = PlacementDialog(self.root, "Add Placement", available_zones=zone_names)
        if d.result:
            self.place_tree.insert("", "end", values=d.result["values"])
            self.placements.append(d.result["spec"])
            self._place_status()

    def _edit_place(self):
        sel = self.place_tree.selection()
        if not sel:
            return
        idx = self.place_tree.index(sel[0])
        zone_names = [self.zone_tree.item(c, "values")[0] for c in self.zone_tree.get_children()]
        d = PlacementDialog(self.root, "Edit Placement",
                            initial=self.place_tree.item(sel[0], "values"),
                            available_zones=zone_names)
        if d.result:
            self.place_tree.item(sel[0], values=d.result["values"])
            self.placements[idx] = d.result["spec"]
            self._place_status()

    def _remove_place(self):
        sel = self.place_tree.selection()
        if sel:
            idx = self.place_tree.index(sel[0])
            self.place_tree.delete(sel[0])
            self.placements.pop(idx)
            self._place_status()

    def _place_status(self):
        c = len(self.place_tree.get_children())
        self.place_status.config(text=f"{c} placement(s)")

    # ── Model Editor Handlers ──
    # ── Model Editor Handlers ──
    def _import_model(self):
        path = filedialog.askopenfilename(
            title="Import Model (GLB/OBJ)",
            filetypes=[("GLB files", "*.glb"), ("OBJ files", "*.obj"), ("All files", "*.*")]
        )
        if not path:
            return
        self._loaded_model_path = path
        self._log(f"Loaded model: {path}")
        self._log("Use Placements and Roads tabs to add/edit placements and roads for this model.")
        
    def _export_model(self):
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

            # Determine terrain generation settings
            out_dir = os.path.dirname(out) or os.getcwd()
            settings_path = os.path.join(out_dir, "generation_settings.lproj")

            use_saved = self.preserve_zones.get() and os.path.exists(settings_path)

            if use_saved:
                self._log(f"Preserving zones from {settings_path}")
                saved = load_project_file(settings_path)
                size = (saved.get("size_w", self.size_w.get()), saved.get("size_h", self.size_h.get()))
                seed = saved.get("seed", self.seed.get())
                roughness = saved.get("roughness", self.roughness.get())
                season = saved.get("season", self.season.get())
                sea_level = saved.get("sea_level", self.sea_level.get())
                water_level = saved.get("water_level", self.water_level.get())
                beach_level = saved.get("beach_level", self.beach_level.get())
                green_level = saved.get("green_level", self.green_level.get())
                mountain_level = saved.get("mountain_level", self.mountain_level.get())
                snow_level = saved.get("snow_level", self.snow_level.get())
                moisture_scale = saved.get("moisture_scale", self.moisture_scale.get())
                noise_octaves = saved.get("noise_octaves", self.noise_octaves.get())
                noise_persistence = saved.get("noise_persistence", self.noise_persistence.get())
                noise_lacunarity = saved.get("noise_lacunarity", self.noise_lacunarity.get())
                noise_frequency = saved.get("noise_frequency", self.noise_base_freq.get())
                noise_jitter = saved.get("noise_jitter", self.noise_jitter.get())
                noise_sigma = saved.get("noise_sigma", self.noise_sigma.get())
                smoothness = saved.get("smoothness", self.smoothness.get())
                disable_features = saved.get("disable_features", self.disable_features.get())
                feature_intensity = saved.get("feature_intensity", self.feature_intensity.get())
                feature_height = saved.get("feature_height", self.feature_height.get())
                zone = saved.get("zone", self._zone_spec())
                zone_blend = saved.get("zone_blend", self.zone_blend_radius.get())
                zone_edge_displacement = saved.get("zone_edge_displacement", self.zone_edge_displacement.get())
                domain_warping = saved.get("domain_warping", self.domain_warping.get())
                seed_off = saved.get("seed_off", self.seed_off.get())
                noise_randomize = saved.get("noise_randomize", self.noise_randomize.get())
                snow_elevation = saved.get("snow_elevation", self.snow_elevation.get())
                world_size = (saved.get("world_width", self.world_width.get()), saved.get("world_length", self.world_length.get()))
                max_height = saved.get("max_height", self.max_height.get())
                thickness = saved.get("thickness", self.thickness.get())
                density = saved.get("density", self.density.get())
                base_radius = saved.get("base_radius", self.base_radius.get())
                peak = saved.get("peak", self.peak.get())
                peak_steepness = saved.get("peak_steepness", self.peak_steepness.get())
                peak_flatness = saved.get("peak_flatness", self.peak_flatness.get())
                peak_roundness = saved.get("peak_roundness", self.peak_roundness.get())
                base_shape = saved.get("base_shape", self.base_shape.get())
                hill_count = saved.get("hill_count", self.hill_count.get())
                hill_amplitude = saved.get("hill_amplitude", self.hill_amplitude.get())
                export_params = EnhancedTerrainParams(
                    size=size,
                    season=season,
                    sea_level=sea_level,
                    water_level=water_level,
                    beach_level=beach_level,
                    green_level=green_level,
                    mountain_level=mountain_level,
                    snow_level=snow_level,
                    moisture_scale=moisture_scale,
                    octaves=noise_octaves if noise_octaves > 0 else 0,
                    persistence=noise_persistence,
                    lacunarity=noise_lacunarity,
                    base_frequency=noise_frequency,
                    noise_jitter=noise_jitter,
                    noise_sigma=noise_sigma,
                )
            else:
                if self.preserve_zones.get():
                    self._log("No saved generation settings found, using current GUI values")
                size = (self.size_w.get(), self.size_h.get())
                seed = self.seed.get()
                roughness = self.roughness.get()
                season = self.season.get()
                sea_level = self.sea_level.get()
                water_level = self.water_level.get()
                beach_level = self.beach_level.get()
                green_level = self.green_level.get()
                mountain_level = self.mountain_level.get()
                snow_level = self.snow_level.get()
                moisture_scale = self.moisture_scale.get()
                noise_octaves = self.noise_octaves.get()
                noise_persistence = self.noise_persistence.get()
                noise_lacunarity = self.noise_lacunarity.get()
                noise_frequency = self.noise_base_freq.get()
                noise_jitter = self.noise_jitter.get()
                noise_sigma = self.noise_sigma.get()
                smoothness = self.smoothness.get()
                disable_features = self.disable_features.get()
                feature_intensity = self.feature_intensity.get()
                feature_height = self.feature_height.get()
                zone = self._zone_spec()
                zone_blend = self.zone_blend_radius.get()
                zone_edge_displacement = self.zone_edge_displacement.get()
                domain_warping = self.domain_warping.get()
                seed_off = self.seed_off.get()
                noise_randomize = self.noise_randomize.get()
                snow_elevation = self.snow_elevation.get()
                world_size = (self.world_width.get(), self.world_length.get())
                max_height = self.max_height.get()
                thickness = self.thickness.get()
                density = self.density.get()
                base_radius = self.base_radius.get()
                peak = self.peak.get()
                peak_steepness = self.peak_steepness.get()
                peak_flatness = self.peak_flatness.get()
                peak_roundness = self.peak_roundness.get()
                base_shape = self.base_shape.get()
                hill_count = self.hill_count.get()
                hill_amplitude = self.hill_amplitude.get()
                export_params = EnhancedTerrainParams(
                    size=size,
                    season=season,
                    sea_level=sea_level,
                    water_level=water_level,
                    beach_level=beach_level,
                    green_level=green_level,
                    mountain_level=mountain_level,
                    snow_level=snow_level,
                    moisture_scale=moisture_scale,
                    octaves=noise_octaves if noise_octaves > 0 else 0,
                    persistence=noise_persistence,
                    lacunarity=noise_lacunarity,
                    base_frequency=noise_frequency,
                    noise_jitter=noise_jitter,
                    noise_sigma=noise_sigma,
                )

            height_map, color_map, _, _ = generate_terrain_for_export(
                size=size,
                seed=seed,
                roughness=roughness,
                season=season,
                sea_level=sea_level,
                water_level=water_level,
                beach_level=beach_level,
                green_level=green_level,
                mountain_level=mountain_level,
                snow_level=snow_level,
                moisture_scale=moisture_scale,
                noise_octaves=noise_octaves,
                noise_persistence=noise_persistence,
                noise_lacunarity=noise_lacunarity,
                noise_frequency=noise_frequency,
                noise_jitter=noise_jitter,
                noise_sigma=noise_sigma,
                smoothness=smoothness,
                disable_features=disable_features,
                feature_intensity=feature_intensity,
                feature_height=feature_height,
                zone=zone,
                zone_blend=zone_blend,
                zone_edge_displacement=zone_edge_displacement,
                domain_warping=domain_warping,
                seed_off=seed_off,
                noise_randomize=noise_randomize,
                snow_elevation=snow_elevation,
                world_size=world_size,
                max_height=max_height,
                thickness=thickness,
                density=density,
                base_radius=base_radius,
                peak=peak,
                peak_steepness=peak_steepness,
                peak_flatness=peak_flatness,
                peak_roundness=peak_roundness,
                base_shape=base_shape,
                hill_count=hill_count,
                hill_amplitude=hill_amplitude,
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
            messagebox.showerror("Export Failed", str(e))

    def _tab_roads(self, nb):
        f = self._scrollable_tab(nb, "Roads")
        f.configure(padding=12)

        cols = ("network", "type", "steep", "width", "flatten", "smooth", "twist", "paint", "noW", "raise")
        self.road_tree = ttk.Treeview(f, columns=cols, show="headings", height=6)
        for c, w in zip(cols, [60, 75, 55, 50, 60, 65, 55, 55, 40, 45]):
            self.road_tree.heading(c, text=c.title())
            self.road_tree.column(c, width=w, anchor="center")
        self.road_tree.pack(fill="x", pady=(0, 4))
        self.road_tree.bind("<Double-1>", lambda e: self._edit_road())

        btnf = ttk.Frame(f)
        btnf.pack(fill="x")
        ttk.Button(btnf, text="Add", command=self._add_road).pack(side="left", padx=2)
        ttk.Button(btnf, text="Edit", command=self._edit_road).pack(side="left", padx=2)
        ttk.Button(btnf, text="Remove", command=self._remove_road).pack(side="left", padx=2)

        self.road_status = ttk.Label(f, text="No road networks")
        self.road_status.pack(anchor="w", pady=(4, 0))

        ttk.Label(f, text=(
            "Each road network connects placements with matching rn=#.\n"
            "Higher network numbers paint over lower. Within a network,\n"
            "Highway > Paved > Dirt when roads cross."
        ), foreground="gray").pack(anchor="w", pady=(8, 0))

    def _add_road(self):
        d = RoadNetworkDialog(self.root)
        if d.result:
            self.road_tree.insert("", "end", values=d.result["values"])
            self._road_status()

    def _edit_road(self):
        sel = self.road_tree.selection()
        if not sel:
            return
        d = RoadNetworkDialog(self.root, "Edit Road Network", initial=self.road_tree.item(sel[0], "values"))
        if d.result:
            self.road_tree.item(sel[0], values=d.result["values"])
            self._road_status()

    def _remove_road(self):
        sel = self.road_tree.selection()
        if sel:
            self.road_tree.delete(sel[0])
            self._road_status()

    def _road_status(self):
        c = len(self.road_tree.get_children())
        self.road_status.config(text=f"{c} road network(s)")

    # ── Tab: Options ──
    def _tab_options(self, nb):
        f = self._scrollable_tab(nb, "Options")
        f.configure(padding=12)

        ttk.Checkbutton(f, text="Export GLB mesh", variable=self.export_mesh).pack(anchor="w", pady=3)
        ttk.Checkbutton(f, text="Single-layer only (no solid base)", variable=self.layer_only).pack(anchor="w", pady=3)
        ttk.Checkbutton(f, text="Export OBJ + MTL + PNG texture", variable=self.export_obj).pack(anchor="w", pady=3)

        ttk.Label(f, text=(
            "GLB is always generated (embed in output folder).\n"
            "OBJ export generates separate .obj, .mtl, and .png files."
        ), foreground="gray").pack(anchor="w", pady=(12, 0))

        ttk.Separator(f, orient="horizontal").pack(fill="x", pady=8)
        cf = ttk.LabelFrame(f, text="Color Reference", padding=8)
        cf.pack(fill="x")
        colors = [
            ("Water (crater pools)", "#1A8FC4", "sky blue"),
            ("Road — dirt", "#5C4033", "brown"),
            ("Road — paved", "#595959", "gray"),
            ("Road — highway", "#262626", "dark gray"),
            ("Beach / dry lakebed", "#D9B382", "sandy"),
            ("Mountain rock", "#6F6F6F", "gray"),
            ("Snow", "#FFFFFF", "white"),
            ("Grassland (summer)", "#2D5A27", "dark green"),
            ("Forest (summer)", "#1A3B1A", "deep green"),
        ]
        for i, (label, code, desc) in enumerate(colors):
            ttk.Label(cf, text=f"{code}  {label}").grid(row=i, column=0, sticky="w", padx=(0, 12))
            ttk.Label(cf, text=f"({desc})", foreground="gray").grid(row=i, column=1, sticky="w")

    def _on_close(self):
        if self.project_modified:
            if not messagebox.askyesno("Unsaved Changes", "Discard unsaved changes?"):
                return
        self.root.destroy()

    # ── Project ──

    def _project_data(self) -> dict:
        zones = []
        for item_id in self.zone_tree.get_children():
            vals = self.zone_tree.item(item_id, "values")
            zones.append({"name": vals[0], "pct": vals[1], "options": vals[2]})
        places = []
        for item_id in self.place_tree.get_children():
            vals = self.place_tree.item(item_id, "values")
            places.append({
                "model": vals[0], "count": vals[1], "target": vals[2],
                "exclude": vals[3], "minh": vals[4], "maxh": vals[5],
                "mind": vals[6], "maxd": vals[7], "edge": vals[8], "scale": vals[9],
                "bands": vals[10] if len(vals) > 10 else "",
                "no_road": vals[11] if len(vals) > 11 else "",
                "road_network": vals[12] if len(vals) > 12 else "",
            })
        return {
            "version": 1,
            "output_name": self.output_name.get(),
            "output_dir": self.output_dir.get(),
            "size_w": self.size_w.get(),
            "size_h": self.size_h.get(),
            "roughness": self.roughness.get(),
            "season": self.season.get(),
            "sea_level": self.sea_level.get(),
            "water_level": self.water_level.get(),
            "beach_level": self.beach_level.get(),
            "green_level": self.green_level.get(),
            "world_width": self.world_width.get(),
            "world_length": self.world_length.get(),
            "max_height": self.max_height.get(),
            "thickness": self.thickness.get(),
            "density": self.density.get(),
            "seed": self.seed.get(),
            "smoothness": self.smoothness.get(),
            "mountain_level": self.mountain_level.get(),
            "snow_level": self.snow_level.get(),
            "snow_elevation": self.snow_elevation.get() or 0.0,
            "moisture_scale": self.moisture_scale.get(),
            "base_radius": self.base_radius.get(),
            "peak": self.peak.get(),
            "peak_steepness": self.peak_steepness.get(),
            "base_shape": self.base_shape.get(),
            "shape_weights": self.shape_weights.get(),
            "hill_count": self.hill_count.get(),
            "hill_amplitude": self.hill_amplitude.get(),
            "road_type": self.road_type.get(),
            "max_steepness": self.max_steepness.get(),
            "road_flatten": self.road_flatten.get(),
            "road_smoothness": self.road_smoothness.get(),
            "road_twist": self.road_twist.get(),
            "road_edge_blend": self.road_edge_blend.get(),
            "road_paint": self.road_paint.get(),
            "place_edge_margin": self.place_edge_var.get(),
            "place_min_dist": self.place_min_dist_var.get(),
            "export_mesh": self.export_mesh.get(),
            "layer_only": self.layer_only.get(),
            "export_obj": self.export_obj.get(),
            "model_editor": {
                "model_path": getattr(self, "_loaded_model_path", ""),
                "placements": [
                    {
                        "model": self.place_tree.item(item_id, "values")[0],
                        "x": float(self.place_tree.item(item_id, "values")[1]),
                        "z": float(self.place_tree.item(item_id, "values")[3]),
                        "rot": float(self.place_tree.item(item_id, "values")[8]),
                        "scale": float(self.place_tree.item(item_id, "values")[9]),
                    }
                    for item_id in self.place_tree.get_children()
                ],
                "roads": [
                    {
                        "network": self.road_tree.item(item_id, "values")[0],
                        "type": self.road_tree.item(item_id, "values")[1],
                        "steep": float(self.road_tree.item(item_id, "values")[2]),
                        "width": float(self.road_tree.item(item_id, "values")[3]),
                        "flatten": float(self.road_tree.item(item_id, "values")[4]),
                        "smooth": float(self.road_tree.item(item_id, "values")[5]),
                        "twist": float(self.road_tree.item(item_id, "values")[6]),
                        "paint": float(self.road_tree.item(item_id, "values")[7]),
                        "noW": self.road_tree.item(item_id, "values")[8] == "1",
                        "raise": self.road_tree.item(item_id, "values")[9] == "1",
                    }
                    for item_id in self.road_tree.get_children()
                ],
            },
            "zones": zones,
            "zone_locks": [1 if item_id in self._zone_locks else 0
                           for item_id in self.zone_tree.get_children()],
            "placements": places,
            "placement_specs": self.placements[:],
            "road_specs": [self.road_tree.item(item_id, "values") for item_id in self.road_tree.get_children()],
        }

    def _apply_project_data(self, data: dict):
        self._new_project()
        self.output_name.set(data.get("output_name", "landscape"))
        self.output_dir.set(data.get("output_dir", os.getcwd()))
        self.size_w.set(data.get("size_w", 128))
        self.size_h.set(data.get("size_h", 128))
        self.roughness.set(data.get("roughness", 30))
        self.season.set(data.get("season", "summer"))
        self.sea_level.set(data.get("sea_level", 0.35))
        self.water_level.set(data.get("water_level", 0.25))
        self.beach_level.set(data.get("beach_level", 0.38))
        self.green_level.set(data.get("green_level", 0.55))
        self.world_width.set(data.get("world_width", 500.0))
        self.world_length.set(data.get("world_length", 500.0))
        self.max_height.set(data.get("max_height", 25.0))
        self.thickness.set(data.get("thickness", 5.0))
        self.density.set(data.get("density", 0.1))
        self.seed.set(data.get("seed", 42))
        self.smoothness.set(data.get("smoothness", 0.0))
        self.noise_randomize.set(data.get("noise_randomize", False))
        self.noise_octaves.set(data.get("noise_octaves", 4))
        self.noise_persistence.set(data.get("noise_persistence", 0.34))
        self.noise_lacunarity.set(data.get("noise_lacunarity", 1.73))
        self.noise_base_freq.set(data.get("noise_frequency", 2.85))
        self.noise_jitter.set(data.get("noise_jitter", 0.08))
        self.noise_sigma.set(data.get("noise_sigma", 1.0))
        self.feature_intensity.set(data.get("feature_intensity", 1.0))
        self.disable_features.set(data.get("disable_features", False))
        self.mountain_level.set(data.get("mountain_level", 0.7))
        self.snow_level.set(data.get("snow_level", 0.85))
        self.snow_elevation.set(data.get("snow_elevation") or 0.0)
        self.moisture_scale.set(data.get("moisture_scale", 1.0))
        self.base_radius.set(data.get("base_radius", 0.5))
        self.peak.set(data.get("peak", 0.0))
        self.peak_steepness.set(data.get("peak_steepness", 1.0))
        self.base_shape.set(data.get("base_shape", "circle"))
        self.shape_weights.set(data.get("shape_weights", ""))
        self.hill_count.set(data.get("hill_count", 1))
        self.hill_amplitude.set(data.get("hill_amplitude", 1.0))
        self.road_type.set(data.get("road_type", "dirt"))
        self.max_steepness.set(data.get("max_steepness", 0.15))
        self.road_flatten.set(data.get("road_flatten", 3))
        self.road_smoothness.set(data.get("road_smoothness", 1.5))
        self.road_twist.set(data.get("road_twist", 0.0))
        self.road_edge_blend.set(data.get("road_edge_blend", 1.0))
        self.road_paint.set(data.get("road_paint", 1.0))
        self.place_edge_var.set(data.get("place_edge_margin", 0))
        self.place_min_dist_var.set(data.get("place_min_dist", 0))
        self.export_mesh.set(data.get("export_mesh", True))
        self.layer_only.set(data.get("layer_only", False))
        self.export_obj.set(data.get("export_obj", False))

        lock_flags = data.get("zone_locks", [])
        for idx, z in enumerate(data.get("zones", [])):
            item_id = self.zone_tree.insert("", "end", values=(z["name"], z["pct"], z["options"]))
            if idx < len(lock_flags) and lock_flags[idx]:
                self._zone_locks.add(item_id)
                self.zone_tree.set(item_id, "lock", "\U0001f512")
        for p in data.get("placements", []):
            vals = (p["model"], p["count"], p["target"], p["exclude"],
                    p["minh"], p["maxh"], p["mind"], p["maxd"], p["edge"], p["scale"],
                    p.get("bands", ""), p.get("no_road", ""), p.get("road_network", ""))
            self.place_tree.insert("", "end", values=vals)
        self.placements[:] = data.get("placement_specs", [])
        for rvals in data.get("road_specs", []):
            self.road_tree.insert("", "end", values=rvals)

        # Restore Model Editor data
        if "model_editor" in data:
            model_data = data["model_editor"]
            if model_data.get("model_path"):
                self._loaded_model_path = model_data["model_path"]
                # Restore placements into regular Placements tab
                self._model_placements = model_data.get("placements", [])
                self._model_roads = model_data.get("roads", [])
                # Reload model
                self._import_model_from_path(self._loaded_model_path)
                # Populate regular Placements tree with model placements
                self.place_tree.delete(*self.place_tree.get_children())
                for p in self._model_placements:
                    vals = (p.get("model", ""), p.get("x", 0), p.get("z", 0),
                            p.get("rot", 0), p.get("scale", 1.0),
                            p.get("bands", ""), p.get("no_road", ""), p.get("network", ""))
                    self.place_tree.insert("", "end", values=vals)
                # Populate regular Roads tree with model roads
                self.road_tree.delete(*self.road_tree.get_children())
                for r in self._model_roads:
                    self.road_tree.insert("", "end", values=(
                        r.get("network", ""), r.get("type", ""), r.get("steep", 0),
                        r.get("width", 0), r.get("flatten", 0), r.get("smooth", 0),
                        r.get("twist", 0), r.get("paint", 0), int(r.get("noW", False)),
                        int(r.get("raise", False))
                    ))

        self._zone_status_update()
        self._place_status()
        self._road_status()
        self.project_modified = False

    def _open_path(self, path: str):
        path = os.path.abspath(path)
        if os.path.isdir(path):
            self._open_directory(path)
        elif path.endswith(PROJECT_EXT):
            self._load_project_file(path)
        else:
            messagebox.showerror("Error", f"Unknown file type: {path}")

    def _open_directory(self, dir_path=None):
        if dir_path is None:
            dir_path = filedialog.askdirectory(title="Select Generator Output Directory")
            if not dir_path:
                return
        data = import_from_placement_json(dir_path)
        if not data:
            messagebox.showerror("Error", f"No placement_data.json found in {dir_path}")
            return
        messagebox.showinfo("Import", f"Imported settings from generator output:\n{dir_path}")
        self._apply_project_data(data)
        self.project_path = None
        self._update_title()
        self._log(f"Imported from: {dir_path}")

    def _open_project(self):
        path = filedialog.askopenfilename(
            title="Open Project",
            filetypes=[("Landscape Project", f"*{PROJECT_EXT}"), ("All Files", "*.*")]
        )
        if path:
            self._load_project_file(path)

    def _load_project_file(self, path: str):
        try:
            data = load_project_file(path)
            self._apply_project_data(data)
            self.project_path = path
            self.project_modified = False
            self._update_title()
            self._log(f"Loaded project: {path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load project:\n{e}")

    def _save_project(self):
        if self.project_path:
            try:
                data = self._project_data()
                save_project_file(self.project_path, data)
                self._original_project_data = data
                self.project_modified = False
                self._update_title()
                self._log(f"Saved project: {self.project_path}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save:\n{e}")
        else:
            self._save_project_as()

    def _save_project_as(self):
        path = filedialog.asksaveasfilename(
            title="Save Project As",
            defaultextension=PROJECT_EXT,
            filetypes=[("Landscape Project", f"*{PROJECT_EXT}"), ("All Files", "*.*")]
        )
        if path:
            self.project_path = path
            self._save_project()

    def _import_from_generator(self):
        self._open_directory()

    def _reset_to_defaults(self):
        self.placements.clear()
        self.has_fixed_placements = False
        self.per_placements_path = None
        self.place_tree.delete(*self.place_tree.get_children())
        self.zone_tree.delete(*self.zone_tree.get_children())
        self.road_tree.delete(*self.road_tree.get_children())
        self._zone_locks.clear()
        self.output_name.set("landscape")
        self.output_dir.set(os.getcwd())
        self.size_w.set(128)
        self.size_h.set(128)
        self.roughness.set(30)
        self.season.set("summer")
        self.sea_level.set(0.35)
        self.water_level.set(0.25)
        self.beach_level.set(0.38)
        self.green_level.set(0.55)
        self.world_width.set(500.0)
        self.world_length.set(500.0)
        self.max_height.set(25.0)
        self.thickness.set(5.0)
        self.density.set(0.1)
        self.seed.set(42)
        self.smoothness.set(0.0)
        self.noise_randomize.set(False)
        self.noise_octaves.set(4)
        self.noise_persistence.set(0.34)
        self.noise_lacunarity.set(1.73)
        self.noise_base_freq.set(2.85)
        self.noise_jitter.set(0.08)
        self.noise_sigma.set(1.0)
        self.feature_intensity.set(1.0)
        self.disable_features.set(False)
        self.mountain_level.set(0.7)
        self.snow_level.set(0.85)
        self.snow_elevation.set(0.0)
        self.moisture_scale.set(1.0)
        self.road_type.set("dirt")
        self.max_steepness.set(0.15)
        self.road_flatten.set(3)
        self.road_smoothness.set(1.5)
        self.road_twist.set(0.0)
        self.road_edge_blend.set(1.0)
        self.road_paint.set(1.0)
        self.place_edge_var.set(0)
        self.place_min_dist_var.set(0)
        self.base_radius.set(0.5)
        self.peak.set(0.0)
        self.peak_steepness.set(1.0)
        self.base_shape.set("circle")
        self.shape_weights.set("")
        self.hill_count.set(1)
        self.hill_amplitude.set(1.0)
        self.export_mesh.set(True)
        self.layer_only.set(False)
        self.export_obj.set(False)
        self._zone_status_update()
        self._place_status()
        self._road_status()

    # ── Actions ──
    def _browse_out(self):
        d = filedialog.askdirectory()
        if d:
            self.output_dir.set(d)

    def _clear_log(self):
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")

    def _log(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")
        self.root.update_idletasks()

    def _open_out(self):
        d = self.output_dir.get().strip() or os.getcwd()
        try:
            os.startfile(d)
        except Exception:
            pass

    def _generate(self):
        if self.process and self.process.poll() is None:
            messagebox.showwarning("Busy", "Generation already running")
            return

        self.has_fixed_placements = False

        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generate.py")
        if not os.path.exists(script):
            messagebox.showerror("Error", f"generate.py not found at {script}")
            return

        out_dir = self.output_dir.get().strip() or os.getcwd()
        os.makedirs(out_dir, exist_ok=True)

        args = [sys.executable, "-B", script,
                "--output", out_dir,
                "--size", str(self.size_w.get()), str(self.size_h.get()),
                "--roughness", str(self.roughness.get()),
                "--sea-level", f"{self.sea_level_m.get() / max(self.max_height.get(), 1):.4f}",
                "--water-level", f"{self.water_level_m.get() / max(self.max_height.get(), 1):.4f}",
                "--beach-level", f"{self.beach_level_m.get() / max(self.max_height.get(), 1):.4f}",
                "--green-level", f"{self.green_level_m.get() / max(self.max_height.get(), 1):.4f}",
                "--season", self.season.get(),
                "--world-size", str(self.world_width.get()), str(self.world_length.get()),
                "--max-height", str(self.max_height.get()),
                "--thickness", str(self.thickness.get()),
                "--density", str(self.density.get()),
                "--seed", str(self.seed.get() if not self.random_seed.get() else random.randint(0, 2**31 - 1)),
                "--mountain-level", f"{self.mountain_level_m.get() / max(self.max_height.get(), 1):.4f}",
                "--snow-level", f"{self.snow_level_m.get() / max(self.max_height.get(), 1):.4f}",
                "--moisture-scale", str(self.moisture_scale.get()),
                "--smoothness", str(self.smoothness.get()),
                "--noise-octaves", str(self.noise_octaves.get()),
                "--noise-persistence", str(self.noise_persistence.get()),
                "--noise-lacunarity", str(self.noise_lacunarity.get()),
                "--noise-frequency", str(self.noise_base_freq.get()),
                "--noise-jitter", str(self.noise_jitter.get()),
                "--noise-sigma", str(self.noise_sigma.get()),
                "--feature-intensity", str(self.feature_intensity.get()),
                "--feature-height", str(self.feature_height.get()),
                "--renormalize-after-zones" if self.renormalize_after_zones.get() else "--no-renormalize-after-zones",
                "--zone-blend", str(self.zone_blend_radius.get()),
                "--zone-edge-displacement", str(self.zone_edge_displacement.get()),
                "--domain-warping", str(self.domain_warping.get()),
                "--base-radius", str(self.base_radius.get()),
                "--peak", str(self.peak.get()),
                "--peak-steepness", str(self.peak_steepness.get()),
                "--peak-flatness", str(self.peak_flatness.get()),
                "--peak-roundness", str(self.peak_roundness.get()),
                "--base-shape", self.base_shape.get(),
                "--hill-count", str(self.hill_count.get()),
                "--hill-amplitude", str(self.hill_amplitude.get()),
                ]

        if self.seed_off.get():
            idx_map = {args[i]: i for i in range(0, len(args), 2)}
            for flag, val in [("--noise-octaves", "0"),
                              ("--smoothness", "0"),
                              ("--noise-jitter", "0"), ("--noise-sigma", "0")]:
                if flag in idx_map:
                    args[idx_map[flag] + 1] = val

        if self.noise_randomize.get():
            args.append("--noise-randomize")

        if self.disable_features.get():
            args.append("--disable-features")

        se = self.snow_elevation.get()
        if se > 0:
            args.extend(["--snow-elevation", str(se)])

        sw = self.shape_weights.get().strip()
        if sw:
            args.extend(["--shape-weights", sw])

        zone_text = self._zone_spec()
        if zone_text:
            args.extend(["--zone", zone_text])

        for spec in self.placements:
            args.extend(["--place", spec])

        if self.placements and self.has_fixed_placements and self.per_placements_path and os.path.exists(self.per_placements_path):
            args.extend(["--fixed-placements", self.per_placements_path])

        if self.placements:
            road_items = self.road_tree.get_children()
            if road_items:
                for item_id in road_items:
                    vals = self.road_tree.item(item_id, "values")
                    parts = [f"network={vals[0]}", f"type={vals[1]}", f"steep={vals[2]}",
                             f"width={vals[3]}", f"flatten={vals[4]}", f"smooth={vals[5]}",
                             f"twist={vals[6]}", f"paint={vals[7]}"]
                    if len(vals) > 8 and vals[8] == "1":
                        parts.append("nowater=1")
                    if len(vals) > 9 and vals[9] == "1":
                        parts.append("raise=1")
                    args.extend(["--road-spec", ",".join(parts)])
            else:
                args.extend(["--road-type", self.road_type.get()])
                args.extend(["--max-steepness", str(self.max_steepness.get())])
                args.extend(["--road-flatten", str(self.road_flatten.get())])
                args.extend(["--road-smoothness", str(self.road_smoothness.get())])
                args.extend(["--road-twist", str(self.road_twist.get())])
                args.extend(["--road-edge-blend", str(self.road_edge_blend.get())])
                args.extend(["--road-paint", str(self.road_paint.get())])

        if self.placements and self.place_edge_var.get() > 0:
            args.extend(["--place-edge-margin", str(self.place_edge_var.get())])
        if self.placements and self.place_min_dist_var.get() > 0:
            args.extend(["--place-min-dist", str(self.place_min_dist_var.get())])

        if self.export_mesh.get():
            args.append("--mesh")
        if self.layer_only.get():
            args.append("--layer")
        if self.export_obj.get():
            args.append("--export-obj")

        self._clear_log()
        self._log("$ " + " ".join(args))
        self._log("Starting generation…")
        self.progress.start()

        def run():
            try:
                self.process = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, encoding="utf-8", errors="replace"
                )
                for line in iter(self.process.stdout.readline, ""):
                    self.root.after(0, self._log, line.rstrip("\r\n"))
                self.process.stdout.close()
                rc = self.process.wait()
                self.root.after(0, self._on_done, rc, out_dir)
            except Exception as e:
                self.root.after(0, self._log, f"Error: {e}")
                self.root.after(0, self.progress.stop)

        threading.Thread(target=run, daemon=True).start()

    def _on_done(self, rc, out_dir):
        self.progress.stop()
        if rc == 0:
            out_name = self.output_name.get().strip() or "landscape"
            src = os.path.join(out_dir, "landscape.glb")
            dst = os.path.join(out_dir, f"{out_name}.glb")
            renamed = False
            if out_name != "landscape" and os.path.exists(src):
                try:
                    if os.path.exists(dst):
                        os.remove(dst)
                    os.rename(src, dst)
                    renamed = True
                except Exception as e:
                    self._log(f"Could not rename: {e}")
            self._log("Generation complete!")
            if renamed:
                self._log(f"Output: {dst}")
            messagebox.showinfo("Done", f"Generation finished.\n{os.path.join(out_dir, out_name + '.glb')}")
        else:
            self._log(f"Generation failed (exit code {rc})")
            messagebox.showerror("Error", f"Generation failed (exit code {rc})")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    LandscapeGeneratorGUI().run()
