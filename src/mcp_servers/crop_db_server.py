import sys
import os
from mcp.server.fastmcp import FastMCP

# Ensure the parent directory is in the path so we can import from database
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.db import get_crop_by_name, list_all_crops, recommend_crops_by_ph

mcp = FastMCP("CropDBService")

@mcp.tool()
def get_crop_details(crop_name: str) -> str:
    """
    Get detailed agronomic requirements and properties for a specific crop.
    
    Args:
        crop_name: The name of the crop (e.g., 'Tomato', 'Wheat')
    """
    crop = get_crop_by_name(crop_name)
    if not crop:
        return f"Crop '{crop_name}' not found in the database."
        
    return (
        f"Crop Profile: {crop['name']}\n"
        f"- Soil pH range: {crop['ideal_ph_min']} - {crop['ideal_ph_max']}\n"
        f"- Growth Temperature range: {crop['min_temp_c']}°C - {crop['max_temp_c']}°C\n"
        f"- Daily Water Requirement: {crop['water_requirement_daily_mm']} mm\n"
        f"- Growth Stages: {crop['growth_stages']}"
    )

@mcp.tool()
def list_crops() -> str:
    """
    List all crops currently supported in the system.
    """
    crops = list_all_crops()
    names = [c["name"] for c in crops]
    return "Supported crops:\n" + "\n".join([f"- {name}" for name in names])

@mcp.tool()
def search_crop_recommendations(ph: float) -> str:
    """
    Find crops recommended for a given soil pH.
    
    Args:
        ph: The pH level of the soil (between 0.0 and 14.0)
    """
    if not (0.0 <= ph <= 14.0):
        return "Error: Invalid pH level. pH must be between 0.0 and 14.0."
        
    recommended = recommend_crops_by_ph(ph)
    if not recommended:
        return f"No crop recommendations found for soil pH {ph}."
        
    results = []
    for crop in recommended:
        results.append(
            f"- {crop['name']} (Ideal pH range: {crop['ideal_ph_min']}-{crop['ideal_ph_max']})"
        )
    return "Recommended Crops:\n" + "\n".join(results)

if __name__ == "__main__":
    mcp.run()
