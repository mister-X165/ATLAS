"""WGS84 imports shared by the interactive map and the local assistant."""
import csv
import io
import json
import math
from pathlib import Path

CITIES=json.loads(Path("web_ar_ui/cities.json").read_text("utf8"))
MAX_FEATURES=10000
MAX_VERTICES=150000
DEPTH={"Point":0,"LineString":1,"MultiPoint":1,"MultiLineString":2,"Polygon":2,"MultiPolygon":3}

def city(query):
    query=query.strip().casefold().replace("ё","е")
    if not query:return []
    def score(place):
        names=[place[k].casefold().replace("ё","е") for k in ("name","english")]
        if query in names:return 0
        if any(name.startswith(query) for name in names):return 1
        if any(query in name for name in names):return 2
        return 3
    return [p for p in sorted(CITIES,key=score) if score(p)<3][:8]

def coordinates(lon,lat):
    if isinstance(lat,bool) or isinstance(lon,bool):raise ValueError("Некорректные координаты")
    x,y=float(lon),float(lat)
    if not (-180<=x<=180 and -90<=y<=90):raise ValueError("Ожидаются долгота и широта WGS84 в градусах")
    return [x,y]

def from_csv(text):
    header=text.splitlines()[0]
    sep=max(",;\t",key=header.count)
    reader=csv.DictReader(io.StringIO(text),delimiter=sep)
    fields={s.strip().lower():s for s in reader.fieldnames or []}
    lat=next((fields[k] for k in ("lat","latitude","широта") if k in fields),None)
    lon=next((fields[k] for k in ("lon","lng","longitude","долгота") if k in fields),None)
    if not lat or not lon:raise ValueError("В CSV нужны столбцы lat и lon либо широта и долгота")
    for i,row in enumerate(reader,2):
        try:
            if None in row:raise ValueError()
            xy=coordinates(row[lon].replace(",","."),row[lat].replace(",","."))
        except (AttributeError,TypeError,ValueError) as error:
            raise ValueError(f"Некорректные координаты в строке {i}") from error
        yield {"geometry":{"type":"Point","coordinates":xy},"properties":row}

def parse(name,text):
    text=text.lstrip("\ufeff").strip()
    if not text:raise ValueError("Пустой слой")
    if len(text.encode())>8_000_000:raise ValueError("Размер слоя превышает 8 МБ")
    if name.lower().endswith(".csv"):items=from_csv(text)
    else:
        data=json.loads(text)
        if not isinstance(data,dict):raise ValueError("Ожидается GeoJSON")
        if "crs" in data and not any(code in str(data["crs"]) for code in ("4326","CRS84")):raise ValueError("Преобразуйте слой в WGS84")
        items=data.get("features") if data.get("type")=="FeatureCollection" else [data]
        if not isinstance(items,list):raise ValueError("Неверный FeatureCollection")
    vertices=0
    def clean(values,depth):
        nonlocal vertices
        if not isinstance(values,list) or not values:raise ValueError("Пустая геометрия")
        if depth:return [clean(v,depth-1) for v in values]
        if len(values)<2:raise ValueError("Нужны две координаты")
        vertices+=1
        if vertices>MAX_VERTICES:raise ValueError("Слишком много вершин")
        return coordinates(*values[:2])
    features=[]
    for index,item in enumerate(items):
        if index>=MAX_FEATURES:raise ValueError("Не более 10 000 объектов в одном слое")
        if not isinstance(item,dict):raise ValueError("Неверный объект")
        geom=item.get("geometry",item)
        if not isinstance(geom,dict) or geom.get("type") not in DEPTH:raise ValueError(f"Неизвестная геометрия объекта {index+1}")
        kind=geom["type"]
        coords=clean(geom.get("coordinates"),DEPTH[kind])
        if kind in ("Polygon","MultiPolygon"):
            for poly in ([coords] if kind=="Polygon" else coords):
                if any(len(r)<4 or r[0]!=r[-1] for r in poly):raise ValueError("Кольцо полигона должно быть замкнуто")
        if kind in ("LineString","MultiLineString") and any(len(line)<2 for line in ([coords] if kind=="LineString" else coords)):raise ValueError("Линия должна содержать минимум две точки")
        props=item.get("properties") or {}
        if not isinstance(props,dict):raise ValueError("Свойства должны быть объектом")
        props={k:str(v)[:1500] for k,v in list(props.items())[:50] if k and k not in ("__proto__","constructor","prototype") and v is not None}
        features.append(dict(type="Feature",geometry=dict(type=kind,coordinates=coords),properties=props))
    if not features:raise ValueError("В слое нет объектов")
    return dict(type="FeatureCollection",features=features)

def distance(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,[*a,*b])
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 12742*math.asin(min(1,math.sqrt(h)))
