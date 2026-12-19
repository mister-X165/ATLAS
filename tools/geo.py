from collections import Counter

from core.geodata import city, coordinates, distance, parse
from core.guard import path, wrap

TOOL=dict(name="geo",risk="read",keys="геоданн координат расстояни geojson широт долгот",help="город | файл.geojson | широта,долгота ; широта,долгота")
def run(args):
    if args.lower().endswith((".geojson",".json",".csv")):
        p=path(args)
        if p.stat().st_size>8_000_000:raise ValueError("Лимит 8 МБ")
        features=parse(args,p.read_text("utf8"))["features"]
        counts=Counter(f["geometry"]["type"] for f in features)
        return wrap(f"{args} · {len(features)} объектов\n"+"\n".join(f"{k} · {v}" for k,v in counts.items()))
    if ";" in args:
        a,b=args.split(";")
        def pair(text):
            lat,lon=map(float,text.split(","))
            return coordinates(lon,lat)[::-1]
        return f"По прямой по поверхности Земли · {distance(pair(a),pair(b)):.2f} км"
    return "\n".join(f"{c['name']} · {c['lat']}, {c['lon']}" for c in city(args)) or "Нет совпадений в локальном справочнике. Используйте поиск на карте."
