import httpx

from core.guard import wrap

TOOL = dict(
    name="weather",
    risk="execute_cmd",
    keys="погод температура улице",
    help="название города",
)


async def run(args):
    async with httpx.AsyncClient(timeout=15) as client:
        result = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": args, "count": 1, "language": "ru"},
        )
        result.raise_for_status()
        places = result.json().get("results", [])
        if not places:
            raise ValueError("Уточните город")
        place = places[0]
        data = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,wind_speed_10m,precipitation",
                "timezone": "auto",
            },
        )
        data.raise_for_status()
        now = data.json()["current"]
        return wrap(
            f"{place['name']}, {now['time']} · {now['temperature_2m']} °C · осадки {now['precipitation']} мм · ветер {now['wind_speed_10m']} км/ч"
        )
