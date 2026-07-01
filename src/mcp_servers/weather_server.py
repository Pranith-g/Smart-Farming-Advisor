import requests
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP Server
mcp = FastMCP("WeatherService")

# WMO Weather Interpretation Codes (Gym translation)
WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    56: "Light freezing drizzle", 57: "Dense freezing drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    66: "Light freezing rain", 67: "Heavy freezing rain",
    71: "Slight snow fall", 73: "Moderate snow fall", 75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail"
}

def get_condition(code: int) -> str:
    return WMO_CODES.get(code, f"Unknown condition (Code: {code})")

@mcp.tool()
def get_weather_forecast(latitude: float, longitude: float) -> str:
    """
    Retrieve current weather conditions and 7-day forecast for a given latitude and longitude.
    Returns temperatures, rainfall, humidity, and weather conditions.
    
    Args:
        latitude: Latitude coordinate (-90 to 90)
        longitude: Longitude coordinate (-180 to 180)
    """
    if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
        return "Error: Coordinates out of bounds. Latitude must be between -90 and 90, Longitude between -180 and 180."
        
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": ["temperature_2m", "relative_humidity_2m", "precipitation", "weather_code"],
        "daily": ["temperature_2m_max", "temperature_2m_min", "precipitation_sum", "weather_code"],
        "timezone": "auto"
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        # 1. Parse Current Weather
        current = data.get("current", {})
        curr_temp = current.get("temperature_2m", "N/A")
        curr_humidity = current.get("relative_humidity_2m", "N/A")
        curr_precip = current.get("precipitation", "N/A")
        curr_code = current.get("weather_code", -1)
        curr_condition = get_condition(curr_code) if curr_code != -1 else "N/A"
        
        # 2. Parse Daily Forecast
        daily = data.get("daily", {})
        time_list = daily.get("time", [])
        temp_max = daily.get("temperature_2m_max", [])
        temp_min = daily.get("temperature_2m_min", [])
        precip_sum = daily.get("precipitation_sum", [])
        weather_codes = daily.get("weather_code", [])
        
        output = []
        output.append("=== CURRENT WEATHER ===")
        output.append(f"Temperature: {curr_temp}°C")
        output.append(f"Relative Humidity: {curr_humidity}%")
        output.append(f"Rainfall: {curr_precip} mm")
        output.append(f"Condition: {curr_condition}")
        output.append("\n=== 7-DAY FORECAST ===")
        
        for i in range(len(time_list)):
            date = time_list[i]
            t_max = temp_max[i] if i < len(temp_max) else "N/A"
            t_min = temp_min[i] if i < len(temp_min) else "N/A"
            prec = precip_sum[i] if i < len(precip_sum) else "N/A"
            code = weather_codes[i] if i < len(weather_codes) else -1
            cond = get_condition(code) if code != -1 else "N/A"
            output.append(f"- {date}: Temp {t_min}°C to {t_max}°C | Rain: {prec}mm | Condition: {cond}")
            
        return "\n".join(output)
        
    except requests.Timeout:
        return "Error: Connection timed out while contacting Open-Meteo."
    except requests.HTTPError as e:
        return f"Error: Open-Meteo API returned an HTTP error code: {e.response.status_code}"
    except requests.RequestException as e:
        return f"Error: Failed to retrieve weather data due to connection issues: {str(e)}"
    except Exception as e:
        return f"Error: An unexpected error occurred: {str(e)}"

if __name__ == "__main__":
    mcp.run()
