from flask import Flask, render_template, request, jsonify, send_from_directory
import requests
import rasterio
import numpy as np
import folium
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from PIL import Image
import io
import base64
import os
import geopandas as gpd
from skimage import measure
from report import generate_report

app = Flask(__name__)
OUTPUT_DIR = "outputs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

def download_bathymetry(bbox):
    r = requests.get("https://ows.emodnet-bathymetry.eu/wcs", params={
        "service": "WCS", "version": "1.0.0", "request": "GetCoverage",
        "coverage": "emodnet:mean_2022", "crs": "EPSG:4326",
        "bbox": f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}",
        "width": "800", "height": "400", "format": "image/tiff"
    })
    path = os.path.join(OUTPUT_DIR, "bathy.tif")
    with open(path, "wb") as f:
        f.write(r.content)
    return path

def get_wfs_layer(bbox, layer, color, name):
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
            gdf = gpd.GeoDataFrame.from_features(data["features"])
            fields = [c for c in gdf.columns if c != "geometry"][:5]
            return folium.GeoJson(
                gdf.to_json(),
                name=name,
                style_function=lambda x, c=color: {"color": c, "fillOpacity": 0.15, "weight": 1.5},
                tooltip=folium.GeoJsonTooltip(fields=fields, aliases=fields)
            )
    except:
        pass
    return None

def get_contours(tif_path, interval):
    with rasterio.open(tif_path) as src:
        data = src.read(1).astype(float)
        data[data == src.nodata] = np.nan
        b = src.bounds
        height, width = data.shape

    min_depth = np.nanmin(data)
    levels = np.arange(interval * np.ceil(min_depth / interval), 0, interval)
    contour_group = folium.FeatureGroup(name="Isobaths", show=True)

    for level in levels:
        filled = np.where(np.isnan(data), 0, data)
        contours = measure.find_contours(filled, level)
        is_labeled_level = (int(level) % 50 == 0)
        for contour in contours:
            coords = []
            for point in contour:
                lat = b.top - (point[0] / height) * (b.top - b.bottom)
                lon = b.left + (point[1] / width) * (b.right - b.left)
                coords.append([lat, lon])
            if len(coords) > 1:
                folium.PolyLine(
                    coords, weight=0.8, color="#1a3a5c", opacity=0.6,
                    tooltip=f"{int(level)} m"
                ).add_to(contour_group)
                if is_labeled_level and len(coords) > 10:
                    mid = coords[len(coords) // 2]
                    folium.Marker(
                        location=mid,
                        icon=folium.DivIcon(
                            html=f'<div style="font-size:9px;color:#1a3a5c;font-family:Arial;'
                                 f'white-space:nowrap;font-weight:bold;">{int(level)} m</div>',
                            icon_size=(40, 12),
                            icon_anchor=(20, 6)
                        )
                    ).add_to(contour_group)

    return contour_group

def make_map(tif_path, bbox, stats, contour_interval):
    with rasterio.open(tif_path) as src:
        data = src.read(1).astype(float)
        data[data == src.nodata] = np.nan
        b = src.bounds

    norm = mcolors.Normalize(vmin=np.nanmin(data), vmax=0)
    rgba = plt.get_cmap("Blues_r")(norm(data))
    rgba[np.isnan(data)] = [0, 0, 0, 0]
    buf = io.BytesIO()
    Image.fromarray((rgba * 255).astype(np.uint8)).save(buf, format="PNG")
    img_b64 = base64.b64encode(buf.getvalue()).decode()

    center = [(b.bottom + b.top) / 2, (b.left + b.right) / 2]
    m = folium.Map(location=center, zoom_start=10, tiles=None)

    folium.TileLayer(
        tiles="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        attr="OpenStreetMap", name="OpenStreetMap"
    ).add_to(m)

    folium.TileLayer(
        tiles="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
        attr="CartoDB", name="CartoDB Positron"
    ).add_to(m)

    folium.raster_layers.ImageOverlay(
        image=f"data:image/png;base64,{img_b64}",
        bounds=[[b.bottom, b.left], [b.top, b.right]],
        opacity=0.7, name="Bathymetry"
    ).add_to(m)

    get_contours(tif_path, contour_interval).add_to(m)

    wfs_layers = [
        ("emodnet:marineprotectedareas", "green", "MPAs"),
        ("emodnet:natura2000areas", "orange", "Natura 2000"),
        ("emodnet:pipelines", "red", "Pipelines"),
    ]
    for layer, color, name in wfs_layers:
        lyr = get_wfs_layer(bbox, layer, color, name)
        if lyr:
            lyr.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    stats_html = f"""
    <div style="position:fixed;bottom:30px;left:30px;z-index:1000;background:white;
    padding:12px 16px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.3);
    font-family:Arial;font-size:13px;">
    <b>Depth statistics</b><br>
    Min: {stats['min']} m &nbsp;|&nbsp; Max: {stats['max']} m &nbsp;|&nbsp; Mean: {stats['mean']} m
    </div>
    """
    m.get_root().html.add_child(folium.Element(stats_html))

    click_js = """
    <div id="depth-box" style="position:fixed;top:10px;left:50%;transform:translateX(-50%);
    z-index:1000;background:white;padding:8px 14px;border-radius:6px;
    box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:Arial;font-size:13px;">
    Click on the sea to get depth
    </div>
    <script>
    document.addEventListener('DOMContentLoaded', function() {
        var maps = Object.values(window).filter(v => v && v._leaflet_id);
        if (!maps.length) {
            setTimeout(function() {
                var m = Object.values(window).find(v => v && v._leaflet_id);
                if (m) attachClick(m);
            }, 1000);
        } else {
            attachClick(maps[0]);
        }
        function attachClick(m) {
            m.on('click', function(e) {
                fetch('/depth?lat=' + e.latlng.lat + '&lon=' + e.latlng.lng)
                .then(r => r.json())
                .then(d => {
                    document.getElementById('depth-box').innerText =
                        d.depth !== null ? 'Depth: ' + d.depth + ' m' : 'No data at this point';
                });
            });
        }
    });
    </script>
    """
    m.get_root().html.add_child(folium.Element(click_js))

    out_path = os.path.join(OUTPUT_DIR, "map.html")
    m.save(out_path)
    return out_path

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/analyze", methods=["POST"])
def analyze():
    bbox = request.json["bbox"]
    contour_interval = int(request.json.get("contour_interval", 50))
    tif = download_bathymetry(bbox)
    with rasterio.open(tif) as src:
        data = src.read(1).astype(float)
        data[data == src.nodata] = np.nan
    stats = {
        "min": round(float(np.nanmin(data)), 1),
        "max": round(float(np.nanmax(data)), 1),
        "mean": round(float(np.nanmean(data)), 1)
    }
    make_map(tif, bbox, stats, contour_interval)
    generate_report(bbox, stats, contour_interval)
    return jsonify({"url": "/result", "report_url": "/report", "stats": stats})

@app.route("/depth")
def depth():
    lat = float(request.args.get("lat"))
    lon = float(request.args.get("lon"))
    tif = os.path.join(OUTPUT_DIR, "bathy.tif")
    try:
        with rasterio.open(tif) as src:
            row, col = src.index(lon, lat)
            data = src.read(1)
            val = data[row, col]
            if val == src.nodata or np.isnan(val):
                return jsonify({"depth": None})
            return jsonify({"depth": round(float(val), 1)})
    except:
        return jsonify({"depth": None})

@app.route("/report")
def report():
    return send_from_directory(OUTPUT_DIR, "report.pdf")

@app.route("/result")
def result():
    return send_from_directory(OUTPUT_DIR, "map.html")

if __name__ == "__main__":
    app.run(debug=True)