"""Kaggle header/thumbnail for Lumoda: 564x284 at 2x (1128x568)."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap

S = Path(sys.argv[1])
cikis = Path(sys.argv[2])

for f in ["segoeui.ttf", "segoeuib.ttf", "segoeuisl.ttf"]:
    font_manager.fontManager.addfont(f"C:/Windows/Fonts/{f}")

ZEMIN = "#0f1723"
YAZI = "#f8fafc"
SOLUK = "#94a3b8"
VURGU = "#6d8dbd"

df = pd.read_parquet(S / "izgara.parquet")
# Stores in id order (outlets fall between the others); weeks in time order.
sira = sorted(df["m"].unique())
izgara = df.pivot(index="m", columns="t", values="v").reindex(sira).to_numpy()

# Empty cells (store closed or not yet open) stay as background.
renk = LinearSegmentedColormap.from_list("raf", ["#e07a5f", "#1e2a3d", "#1a4b8f", "#a5b4fc"])
renk.set_bad(ZEMIN)

W, H = 1128, 568
fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=ZEMIN)

# Data grid on the right ~62% of the canvas, fading toward the text.
ax = fig.add_axes([0.38, 0.0, 0.62, 1.0])
ax.imshow(np.ma.masked_invalid(izgara), aspect="auto", cmap=renk, vmin=0.2, vmax=1.0, interpolation="nearest")
ax.set_axis_off()
solma = fig.add_axes([0.38, 0.0, 0.62, 1.0])
gradyan = np.linspace(1, 0, 256)[None, :] ** 1.6
solma.imshow(np.dstack([np.full((1, 256, 3), [15 / 255, 23 / 255, 35 / 255]), gradyan[..., None]])[0][None, ...][0][None],
             aspect="auto", extent=[0, 1, 0, 1])
solma.set_axis_off()

# Text block, left.
fig.text(0.055, 0.70, "LUMODA", color=YAZI, fontsize=50, fontweight="bold", family="Segoe UI")
fig.text(0.058, 0.585, "Synthetic fashion retail chain", color=YAZI, fontsize=19, family="Segoe UI")
fig.text(0.058, 0.43, "84 stores + online  ·  2023–2025\n8,506 SKUs  ·  sales, stock, shipments,\nplans and CRM",
         color=SOLUK, fontsize=13.5, family="Segoe UI", linespacing=1.55, va="top")
fig.text(0.058, 0.085, "perakendeanalitigi.com", color=VURGU, fontsize=12.5, family="Segoe UI", fontweight="bold")

fig.savefig(cikis, dpi=100, facecolor=ZEMIN)
print(cikis)
