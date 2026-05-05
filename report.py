import numpy as np
import rasterio
import geopandas as gpd
import requests
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
from datetime import datetime
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import io
import os

OUTPUT_DIR = "outputs"

def bathy_image(tif_path, contour_interval):
    with rasterio.open(tif_path) as src:
        data = src.read(1).astype(float)
        data[data == src.nodata] = np.nan
        b = src.bounds

    norm = mcolors.Normalize(vmin=np.nanmin(data), vmax=0)
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.imshow(data, cmap="Blues_r", norm=norm,
              extent=[b.left, b.right, b.bottom, b.top])

    min_depth = np.nanmin(data)
    levels = np.arange(contour_interval * np.ceil(min_depth / contour_interval), 0, contour_interval)
    filled = np.where(np.isnan(data), 0, data)
    x = np.linspace(b.left, b.right, data.shape[1])
    y = np.linspace(b.top, b.bottom, data.shape[0])
    cs = ax.contour(x, y, filled, levels=levels, colors="#1a3a5c", linewidths=0.5, alpha=0.7)
    label_levels = [l for l in levels if int(l) % 50 == 0]
    ax.clabel(cs, levels=label_levels, fmt="%d m", fontsize=6, inline=True)

    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(f"Bathymetry — EMODnet DTM 2022 — Isobaths every {contour_interval} m")
    cbar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="Blues_r"), ax=ax)
    cbar.set_label("Depth (m)")
    buf = io.BytesIO()
    plt.savefig(buf, format="PNG", dpi=150, bbox_inches="tight")
    plt.close()
    buf.seek(0)
    return buf

def get_wfs_data(bbox, layer):
    url = "https://ows.emodnet-humanactivities.eu/wfs"
    params = {
        "service": "WFS", "version": "1.0.0", "request": "GetFeature",
        "typeName": layer, "outputFormat": "application/json",
        "bbox": f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]},EPSG:4326"
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        data = r.json()
        if data.get("features"):
            return gpd.GeoDataFrame.from_features(data["features"])
    except:
        pass
    return None

def make_table(data, cols, headers):
    rows = [headers]
    for _, row in data.iterrows():
        rows.append([str(row.get(c, ""))[:40] for c in cols])
    t = Table(rows, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2c7bb6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f6fc")]),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t

def generate_report(bbox, stats, contour_interval=50):
    tif_path = os.path.join(OUTPUT_DIR, "bathy.tif")
    out_path = os.path.join(OUTPUT_DIR, "report.pdf")

    doc = SimpleDocTemplate(out_path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("title", parent=styles["Title"], fontSize=20,
        textColor=colors.HexColor("#2c7bb6"), spaceAfter=6)
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontSize=13,
        textColor=colors.HexColor("#2c7bb6"), spaceBefore=14, spaceAfter=6)
    normal = styles["Normal"]
    normal.fontSize = 9

    story = []

    story.append(Paragraph("Coastal Risk Reporter", title_style))
    story.append(Paragraph(f"Analysis date: {datetime.now().strftime('%Y-%m-%d %H:%M')}", normal))
    story.append(Paragraph(f"Bounding box: {bbox[0]}°E {bbox[1]}°N — {bbox[2]}°E {bbox[3]}°N", normal))
    story.append(Spacer(1, 0.5*cm))

    story.append(Paragraph("1. Bathymetry", h1))
    img_buf = bathy_image(tif_path, contour_interval)
    story.append(RLImage(img_buf, width=16*cm, height=7*cm))
    story.append(Spacer(1, 0.3*cm))
    depth_table = Table(
        [["Min depth (m)", "Max depth (m)", "Mean depth (m)"],
         [stats["min"], stats["max"], stats["mean"]]]
    )
    depth_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2c7bb6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
    ]))
    story.append(depth_table)

    sections = [
        ("2. Marine Protected Areas", "emodnet:marineprotectedareas",
         ["name", "designatio", "iucn_cat", "country"], ["Name", "Designation", "IUCN Cat.", "Country"]),
        ("3. Natura 2000", "emodnet:natura2000areas",
         ["sitename", "sitecode", "country"], ["Site Name", "Code", "Country"]),
        ("4. Pipelines", "emodnet:pipelines",
         ["name", "status", "medium", "country"], ["Name", "Status", "Medium", "Country"]),
    ]

    for title, layer, cols, headers in sections:
        story.append(Paragraph(title, h1))
        gdf = get_wfs_data(bbox, layer)
        if gdf is not None and len(gdf) > 0:
            story.append(make_table(gdf, cols, headers))
        else:
            story.append(Paragraph("No data found in this area.", normal))
        story.append(Spacer(1, 0.3*cm))

    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("Data sources", h1))
    story.append(Paragraph("Bathymetry: EMODnet Bathymetry WCS — https://www.emodnet-bathymetry.eu/", normal))
    story.append(Paragraph("Vector layers: EMODnet Human Activities WFS — https://www.emodnet-humanactivities.eu/", normal))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph("<i>Disclaimer: data for preliminary assessment only. Always verify with official sources.</i>", normal))

    doc.build(story)
    return out_path