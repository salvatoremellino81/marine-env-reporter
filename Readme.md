# Marine Environmental Reporter

A web tool for rapid marine environmental analysis using open European data.

## What it does

Draw a bounding box on the map to instantly retrieve and visualize:

- **Bathymetry** (EMODnet DTM 2022) with click-to-query depth
- **Isobaths** with selectable interval (10 / 25 / 50 / 100 m)
- **Marine Protected Areas** (Regional Sea Conventions)
- **Natura 2000** sites
- **Offshore pipelines**
- **Depth statistics** (min, max, mean)
- **PDF report** with map, isobaths, statistics and data tables

## Installation

```bash
git clone https://github.com/salvatoremellino81/marine-env-reporter.git
cd marine-env-reporter
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser.

## Coverage

Works for all European seas and adjacent Atlantic waters covered by EMODnet.
Resolution varies by area — higher detail in well-surveyed regions such as
the Mediterranean, North Sea, and Baltic.

## Data sources

- Bathymetry: [EMODnet Bathymetry WCS](https://www.emodnet-bathymetry.eu/)
- Vector layers: [EMODnet Human Activities WFS](https://www.emodnet-humanactivities.eu/)

## Stack

Python · Flask · Folium · Rasterio · GeoPandas · ReportLab · scikit-image · Leaflet.js
