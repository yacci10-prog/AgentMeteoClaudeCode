import sys
sys.stdout.reconfigure(encoding="utf-8")
from dotenv import load_dotenv
load_dotenv()
import os
import anthropic
import requests

client = anthropic.Anthropic(api_key=os.environ.get("TEST_ANTHRO_API"))

WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Icy fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    80: "Slight showers", 81: "Moderate showers", 82: "Violent showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with heavy hail",
}

tools = [
    {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "The city to get weather for"}
            },
            "required": ["city"],
        },
    },
    {
        "name": "get_forecast",
        "description": "Get the 5-day weather forecast for a city.",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "The city to get the forecast for"}
            },
            "required": ["city"],
        },
    },
]

def get_weather(city):
    geo = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "language": "en", "format": "json"},
        timeout=10,
    ).json()
    if not geo.get("results"):
        return f"City '{city}' not found."
    loc = geo["results"][0]
    weather = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": loc["latitude"],
            "longitude": loc["longitude"],
            "current": "temperature_2m,apparent_temperature,weathercode,windspeed_10m,relative_humidity_2m,precipitation",
        },
        timeout=10,
    ).json()
    c = weather["current"]
    condition = WMO_CODES.get(c["weathercode"], "Unknown")
    return (
        f"Weather in {loc['name']}, {loc.get('country', '')}: {condition}, "
        f"{c['temperature_2m']}°C (feels like {c['apparent_temperature']}°C), "
        f"humidity {c['relative_humidity_2m']}%, "
        f"wind {c['windspeed_10m']} km/h, "
        f"precipitation {c['precipitation']} mm"
    )

def get_forecast(city):
    geo = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "language": "en", "format": "json"},
        timeout=10,
    ).json()
    if not geo.get("results"):
        return f"City '{city}' not found."
    loc = geo["results"][0]
    weather = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": loc["latitude"],
            "longitude": loc["longitude"],
            "daily": "weathercode,temperature_2m_max,temperature_2m_min,precipitation_sum,windspeed_10m_max",
            "forecast_days": 5,
            "timezone": "auto",
        },
        timeout=10,
    ).json()
    daily = weather["daily"]
    lines = [f"5-day forecast for {loc['name']}, {loc.get('country', '')}:"]
    for i in range(5):
        condition = WMO_CODES.get(daily["weathercode"][i], "Unknown")
        lines.append(
            f"  {daily['time'][i]}: {condition}, "
            f"↑{daily['temperature_2m_max'][i]}°C ↓{daily['temperature_2m_min'][i]}°C, "
            f"precip {daily['precipitation_sum'][i]} mm, "
            f"wind {daily['windspeed_10m_max'][i]} km/h"
        )
    return "\n".join(lines)

def run_tool(name, tool_input):
    if name == "get_weather":
        return get_weather(tool_input["city"])
    if name == "get_forecast":
        return get_forecast(tool_input["city"])
    raise ValueError(f"Unknown tool: {name}")

print("Weather agent ready. Type a city name, or 'quit' to exit.\n")

while True:
    city = input("City: ").strip()
    if city.lower() in ("quit", "exit", "q"):
        break
    if not city:
        continue

    messages = [{"role": "user", "content": f"Give me the current weather and 5-day forecast for {city}."}]

    while True:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            tools=tools,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if block.type == "text":
                    print(block.text)
            print()
            break

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = run_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})