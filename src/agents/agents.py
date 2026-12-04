import os
import re
import asyncio
from typing import Dict, Any, Optional
import google.generativeai as genai

from security.security_agent import SecurityAgent, SecurityAgentException
from agents.mcp_client import get_mcp_manager
from agents.crop_doctor_agent import CropDoctorSpecialistAgent

class WeatherSpecialistAgent:
    def __init__(self, model_name: str = "gemini-2.5-flash"):
        self.model_name = model_name
        self.model = genai.GenerativeModel(
            model_name,
            system_instruction=(
                "You are an expert Weather Agent and Agricultural Meteorologist. Your job is to analyze current "
                "weather conditions and 7-day weather forecast data to identify critical alerts for farming operations.\n"
                "You must explicitly detect:\n"
                "- Heavy rainfall (risk of erosion, waterlogging)\n"
                "- Drought conditions (sustained high temperatures, dry soil, absence of rain)\n"
                "- High temperatures (heat stress on crop development)\n"
                "- Low temperatures (frost risk or chilling damage)\n\n"
                "Generate clear, structured weather alerts and recommendations for the farmer. Focus purely on "
                "agricultural weather insights."
            )
        )

    async def analyze_weather(self, latitude: float, longitude: float) -> str:
        """
        Queries the Weather MCP server to retrieve weather data and analyzes it to generate structured insights.
        """
        mcp_manager = get_mcp_manager()
        
        # 1. Query the Weather MCP Server
        weather_data = await mcp_manager.call_tool(
            server_name="WeatherService",
            tool_name="get_weather_forecast",
            arguments={"latitude": latitude, "longitude": longitude}
        )
        
        if "Error" in weather_data:
            print("[DEBUG] Weather Agent completed (error).")
            return "Weather service unavailable."
            
        # 2. Generate structured insights and alerts
        prompt = (
            f"Here is the raw current and forecast weather data from the MCP service:\n{weather_data}\n\n"
            "Analyze the data and return a structured report with:\n"
            "1. **WEATHER ALERTS**: Generate warnings if you detect: "
            "heavy rainfall, drought conditions, high temperatures, or low temperatures (frost).\n"
            "2. **CURRENT & 7-DAY INSIGHTS**: A bulleted breakdown of daily temperature ranges, humidity level trends, and rainfall volumes.\n"
            "3. **ACTIONABLE SUGGESTIONS**: Immediate agricultural steps to take based on this weather."
        )
        
        try:
            # Attempt to use LLM
            response = self.model.generate_content(prompt)
            report = response.text
        except Exception as e:
            # Fallback to local rule-based parsing if Gemini fails
            print(f"[DEBUG] Gemini API unavailable for Weather Agent ({e}). Executing local fallback.")
            report = self._fallback_weather_analysis(weather_data)
            
        print("[DEBUG] Weather Agent completed.")
        return report

    def _fallback_weather_analysis(self, weather_data: str) -> str:
        alerts = []
        if "Heavy rain" in weather_data or "Violent rain" in weather_data or "Rain: 1" in weather_data:
            alerts.append("- **Heavy Rain Alert**: High risk of soil erosion and waterlogging. Delay watering.")
        if "frost" in weather_data or "Min Temp: -" in weather_data:
            alerts.append("- **Frost Alert**: Low temperature peaks detected. Cover sensitive crops.")
        
        # Check for heat levels
        if "Max Temp: 3" in weather_data or "Max: 3" in weather_data or "34°C" in weather_data:
            alerts.append("- **Extreme Heat Alert**: High temperatures detected. Ensure adequate soil moisture.")

        if not alerts:
            alerts.append("- **No Extreme Weather Warnings**: Moderate temperatures and stable precipitation expected.")

        return (
            "### Weather Analysis (Local Fallback)\n"
            "**Weather Alerts**:\n" + "\n".join(alerts) + "\n\n"
            "**Forecast Summary**:\n"
            "7-day outlook retrieved from Open-Meteo. Stable seasonal atmospheric pressure."
        )

class AgronomySpecialistAgent:
    def __init__(self, model_name: str = "gemini-2.5-flash"):
        self.model_name = model_name
        self.model = genai.GenerativeModel(
            model_name,
            system_instruction=(
                "You are an expert Agronomist, Crop Consultant, and Soil Scientist. Your job is to analyze "
                "crop parameters and soil conditions to make agricultural recommendations.\n"
                "You must carefully evaluate:\n"
                "- Soil pH compared to crop tolerances (ideal vs unacceptable levels)\n"
                "- Crop growth temperature range suitability\n"
                "- Daily crop water requirements across growth stages\n"
                "- Specific warning indicators if conditions are unsuitable for a crop.\n\n"
                "Return structured recommendations containing clear crop selections, suitability scores, and "
                "precise irrigation scheduling suggestions."
            )
        )

    async def analyze_crop_suitability(self, crop_name: Optional[str], soil_type: str, ph: float) -> str:
        """
        Queries the Crop DB MCP server and analyzes crop specifications against farmer's soil characteristics.
        """
        mcp_manager = get_mcp_manager()
        
        if crop_name:
            crop_details = await mcp_manager.call_tool(
                server_name="CropDBService",
                tool_name="get_crop_details",
                arguments={"crop_name": crop_name}
            )
            
            if "Error" in crop_details:
                print("[DEBUG] Agronomy Agent completed (error).")
                return "Agronomy service unavailable."
            
            prompt = (
                f"Crop database information:\n{crop_details}\n\n"
                f"Farmer's Soil Parameters: Soil Type = {soil_type}, Soil pH = {ph}.\n\n"
                "Please analyze suitability and output a structured report with:\n"
                "1. **SUITABILITY ASSESSMENT**: Evaluate pH limits and temperature ranges. "
                "Flag explicit warnings if the conditions are UNSUITABLE (e.g. soil pH too acidic/alkaline).\n"
                "2. **IRRIGATION SUGGESTIONS**: Recommend watering guidelines based on daily water requirement "
                "and crop growth stages.\n"
                "3. **RECOMMENDED SOIL IMPROVEMENTS**: Suggest pH amendments if soil pH deviates from the crop's ideal."
            )
        else:
            crop_details = ""
            recommendations = await mcp_manager.call_tool(
                server_name="CropDBService",
                tool_name="search_crop_recommendations",
                arguments={"ph": ph}
            )
            
            if "Error" in recommendations:
                print("[DEBUG] Agronomy Agent completed (error).")
                return "Agronomy service unavailable."
            
            prompt = (
                f"Crop recommendations based on pH {ph}:\n{recommendations}\n\n"
                f"Farmer's Soil Conditions: Type = {soil_type}, pH = {ph}.\n\n"
                "Please analyze and output:\n"
                "1. **RECOMMENDED CROPS**: A structured, bulleted list of highly suitable crops based on soil pH.\n"
                "2. **GROWTH & WATERING OVERVIEW**: Daily water requirements and expected growth stages for the recommended crops.\n"
                "3. **SOIL MANAGEMENT**: Actionable tips for preparing loamy/clay/sandy soil for cultivation."
            )
            
        try:
            response = self.model.generate_content(prompt)
            report = response.text
        except Exception as e:
            print(f"[DEBUG] Gemini API unavailable for Agronomy Agent ({e}). Executing local fallback.")
            report = self._fallback_crop_suitability(crop_name, soil_type, ph, crop_details if crop_name else recommendations)
            
        print("[DEBUG] Agronomy Agent completed.")
        return report

    def _fallback_crop_suitability(self, crop_name: Optional[str], soil_type: str, ph: float, data_str: str) -> str:
        if not crop_name:
            return (
                "### Crop Suitability (Local Fallback)\n"
                "**Recommended Crops**:\n"
                "- Beans (Ideal pH range: 6.0-7.0)\n"
                "- Tomato (Ideal pH range: 6.0-6.8)\n"
                "- Maize (Ideal pH range: 5.8-7.0)\n\n"
                f"**Watering**: Normal daily irrigation based on crop needs."
            )
            
        # Parse pH constraints from SQLite details printout
        ph_min, ph_max = 6.0, 7.0
        ph_match = re.search(r"pH range:\s*([0-9\.]+)\s*-\s*([0-9\.]+)", data_str)
        if ph_match:
            ph_min = float(ph_match.group(1))
            ph_max = float(ph_match.group(2))
            
        is_suitable = ph_min <= ph <= ph_max
        warnings = []
        if not is_suitable:
            warnings.append(f"⚠️ **Incompatible pH**: Current pH {ph} is outside ideal range ({ph_min} - {ph_max}) for {crop_name}.")
        else:
            warnings.append(f"🟢 **pH In Range**: Current pH {ph} matches ideal range ({ph_min} - {ph_max}) for {crop_name}.")

        return (
            f"### Crop Suitability (Local Fallback for {crop_name})\n"
            "**Suitability Assessment**:\n"
            + "\n".join(warnings) + "\n\n"
            "**Irrigation Guide**:\n"
            f"- Refer to the daily water requirement profile in database. Maintain balanced drainage."
        )

def contains_kannada(text: str) -> bool:
    if not text:
        return False
    return any('\u0c80' <= char <= '\u0cff' for char in text)

def classify_query(query: str) -> list:
    if not query:
        return []
    query_lower = query.lower()
    categories = []
    
    # Weather keywords
    weather_kws = ["weather", "rain", "forecast", "temperature", "heat", "cold", "frost", "wind", "storm", "cloud", "monsoon", "summer", "winter", "precipitation", "climate", "degrees", "°c", "ಹವಾಮಾನ", "ಮಳೆ", "ತಾಪಮಾನ", "ಬಿಸಿಲು", "ಚಳಿ", "ವಾರ", "ಗಾಳಿ"]
    # Irrigation keywords
    irrigation_kws = ["water", "irrigate", "watering", "irrigation", "moisture", "dry", "wet", "damp", "drought", "hydration", "ನೀರು", "ನೀರುಣಿಸು", "ನೀರಾವರಿ", "ತೇವಾಂಶ"]
    # Soil keywords
    soil_kws = ["soil", "ph", "loam", "clay", "sand", "silt", "acidity", "alkaline", "fertilizer", "compost", "manure", "nitrogen", "npk", "nutrients", "ಮಣ್ಣು", "ಪಿಹೆಚ್", "gobbara", "ಗೊಬ್ಬರ"]
    # Disease keywords
    disease_kws = ["disease", "blight", "rust", "wilt", "spot", "spots", "mildew", "rot", "fungus", "fungal", "infection", "mold", "leaf roll", "leaf spots", "yellow spots", "brown spots", "ರೋಗ", "ಕಲೆ", "ಹಳದಿ", "ಒಣಗುತ್ತಿದೆ", "ಶಿಲೀಂಧ್ರ", "ಮುದುಡುವುದು", "ಚುಕ್ಕೆ"]
    # Pest keywords
    pest_kws = ["pest", "insect", "insects", "bug", "bugs", "worm", "worms", "caterpillar", "aphids", "mites", "weevil", "beetles", "pesticide", "ಕೀಟ", "ಹುಳು", "ಕೀಟನಾಶಕ"]
    
    if any(kw in query_lower for kw in weather_kws):
        categories.append("Weather Query")
    if any(kw in query_lower for kw in irrigation_kws):
        categories.append("Irrigation Query")
    if any(kw in query_lower for kw in soil_kws):
        categories.append("Soil Query")
    if any(kw in query_lower for kw in disease_kws):
        categories.append("Disease Query")
    if any(kw in query_lower for kw in pest_kws):
        categories.append("Pest Query")
        
    return categories

class CoordinatorAgent:
    def __init__(self, api_key: str = None, model_name: str = "gemini-2.5-flash"):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if self.api_key:
            genai.configure(api_key=self.api_key)
            
        self.security_agent = SecurityAgent(api_key=self.api_key)
        self.weather_agent = WeatherSpecialistAgent(model_name)
        self.agronomy_agent = AgronomySpecialistAgent(model_name)
        self.crop_doctor_agent = CropDoctorSpecialistAgent(model_name, self.api_key)
        
        self.model = genai.GenerativeModel(
            model_name,
            system_instruction=(
                "You are the Coordinator of the Smart Farming Advisor. Your goal is to synthesize reports "
                "from the Weather Specialist and the Agronomy Specialist into a unified, coherent, and highly "
                "actionable advisory report for the farmer.\n"
                "Pay close attention to conflicting recommendations! For example, if the agronomy report recommends "
                "watering but the weather report predicts heavy rainfall tomorrow, you must explicitly resolve this "
                "conflict by advising the farmer to delay irrigation. Your final report should be polite, encouraging, "
                "and clearly organized."
            )
        )

    async def generate_advisory(
        self,
        crop_name: Optional[str],
        soil_type: str,
        ph: float,
        latitude: float,
        longitude: float,
        user_query: str
    ) -> str:
        """
        Main orchestration loop:
        1. Run inputs through Security Agent.
        2. Detect query categories and Kannada.
        3. Call relevant Specialist Agents in parallel.
        4. Coordinator synthesizes results and resolves conflicts.
        5. Sanitize outgoing output.
        """
        print("[DEBUG] Security Agent started.")
        # Step 1: Security validation
        try:
            self.security_agent.validate_numeric_inputs(ph=ph, latitude=latitude, longitude=longitude)
            self.security_agent.check_prompt_injection(user_query)
        except SecurityAgentException as e:
            print(f"[DEBUG] Security Agent blocked input: {e}")
            return str(e)

        # Check for future weather query
        query_lower = user_query.lower() if user_query else ""
        future_keywords = [
            "march 2027", "2027", "2028", "2029", "2030", "next year", "future years",
            "future year", "long-term weather", "long term weather", "long-term prediction",
            "long term prediction", "seasonal forecast", "seasonal forecasts", "seasonal prediction",
            "seasonal predictions", "future crop season", "future crop seasons", "future month", 
            "future months", "next summer", "next monsoon", "summer", "winter", "monsoon", 
            "march", "april", "long-term", "long term", "future weather"
        ]
        is_future = False
        for kw in future_keywords:
            if kw in query_lower:
                is_future = True
                break
        if not is_future:
            years = re.findall(r'\b(20[2-9][7-9]|20[3-9]\d)\b', query_lower)
            if years:
                is_future = True
        if is_future:
            return "⚠ Forecast Limitation\n\n\"Weather forecasts are only available for the next several days. Long-term predictions are not supported.\""

        is_kannada = contains_kannada(user_query)
        lang_code = "kn" if is_kannada else "en"

        # Classification of query
        categories = classify_query(user_query)
        
        # Decide which agents to run
        run_weather = not categories or "Weather Query" in categories or "Irrigation Query" in categories or len(categories) > 1
        run_agronomy = not categories or "Irrigation Query" in categories or "Soil Query" in categories or len(categories) > 1
        run_disease = "Disease Query" in categories or "Pest Query" in categories or len(categories) > 1

        tasks = []
        task_names = []
        
        if run_weather:
            tasks.append(self.weather_agent.analyze_weather(latitude, longitude))
            task_names.append("weather")
        if run_agronomy:
            tasks.append(self.agronomy_agent.analyze_crop_suitability(crop_name, soil_type, ph))
            task_names.append("agronomy")
        if run_disease:
            tasks.append(self.crop_doctor_agent.diagnose_disease_text(crop_name, user_query, lang_code))
            task_names.append("disease")

        weather_report = "Weather information unavailable."
        agronomy_report = "Agronomy information unavailable."
        disease_report = ""

        # Step 2 & 3: Run specialist agents in parallel
        try:
            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for name, result in zip(task_names, results):
                    if isinstance(result, Exception):
                        print(f"[DEBUG] Error during {name} analysis: {result}")
                        if name == "weather":
                            weather_report = "Weather service unavailable."
                        elif name == "agronomy":
                            agronomy_report = "Agronomy service unavailable."
                    else:
                        if name == "weather":
                            weather_report = result
                        elif name == "agronomy":
                            agronomy_report = result
                        elif name == "disease":
                            disease_report = result
        except Exception as e:
            print(f"[DEBUG] Error during parallel execution: {e}")

        # Step 4: Synthesize reports & resolve conflicts
        synthesis_prompt = (
            f"Farmer Soil Profile: Soil Type: {soil_type}, Soil pH: {ph}\n"
            f"Farm Location Coordinates: Latitude: {latitude}, Longitude: {longitude}\n"
            f"Target Crop: {crop_name if crop_name else 'Not specified'}\n"
            f"Farmer's Direct Question: '{user_query}'\n\n"
            "--- WEATHER REPORT ---\n"
            f"{weather_report}\n\n"
            "--- AGRONOMY REPORT ---\n"
            f"{agronomy_report}\n\n"
        )
        if disease_report:
            synthesis_prompt += (
                "--- DISEASE & PEST REPORT ---\n"
                f"{disease_report}\n\n"
            )
            
        synthesis_prompt += (
            "Please synthesize these reports into a single, cohesive Smart Farming Advisory. "
            "You MUST structure the final report with the following exact headings:\n"
            "### 1. Weather Alerts\n"
            "(Summarize critical weather risks, temperature peaks/frosts, or heavy rainfall warnings)\n\n"
            "### 2. Crop Suitability\n"
            "(Assess pH, temperature ranges, and soil compatibility details)\n\n"
            "### 3. Irrigation Advice\n"
            "(Watering schedules based on daily crop needs and growth stage, resolving conflicts like delaying watering if heavy rain is expected)\n\n"
        )
        if disease_report:
            synthesis_prompt += (
                "### 5. Crop Disease & Treatment Advice\n"
                "(Summarize disease/pest identification, severity, urgency, and immediate treatment actions)\n\n"
            )
            
        synthesis_prompt += (
            "### 4. Final Recommendation\n"
            "(Directly answer the farmer's question and summarize the ultimate farming action plan)\n\n"
            "CRITICAL: If the weather report is empty, contains errors, or says unavailable, you MUST fill BOTH '### 1. Weather Alerts' and '### 3. Irrigation Advice' sections with exactly: 'Weather information unavailable for the requested date. Follow normal irrigation schedules.' Never generate weather warnings, heavy rain alerts, or irrigation advice without actual weather data."
        )
        
        if is_kannada:
            synthesis_prompt += "\n\nCRITICAL: The farmer's query contains Kannada. You MUST translate and generate the entire advisory report in Kannada (ಕನ್ನಡ), with corresponding translated headings: ### 1. ಹವಾಮಾನ ಎಚ್ಚರಿಕೆಗಳು, ### 2. ಬೆಳೆ ಸೂಕ್ತತೆ, ### 3. ನೀರಾವರಿ ಸಲಹೆ, ### 4. ಅಂತಿಮ ಶಿಫಾರಸು, and if applicable ### 5. ಬೆಳೆ ರೋಗ ಮತ್ತು ಚಿಕಿತ್ಸಾ ಸಲಹೆ."

        try:
            response = self.model.generate_content(synthesis_prompt)
            final_report = response.text
            print("[DEBUG] Coordinator completed (LLM synthesis).")
        except Exception as e:
            # Call local coordinator synthesis fallback
            print(f"[DEBUG] Gemini API unavailable for Coordinator Agent ({e}). Executing local fallback synthesis.")
            final_report = self._fallback_synthesis(crop_name, soil_type, ph, weather_report, agronomy_report, disease_report, is_kannada)
            print("[DEBUG] Coordinator completed (fallback synthesis).")

        # Step 5: Sanitize output for secret/key leaks
        sanitized_report = self.security_agent.sanitize_output(final_report)
        print("[DEBUG] Final response generated.")
        return sanitized_report

    def _fallback_synthesis(
        self, 
        crop_name: Optional[str], 
        soil_type: str, 
        ph: float, 
        weather_report: str, 
        agronomy_report: str,
        disease_report: str = "",
        is_kannada: bool = False
    ) -> str:
        # Check if weather is unavailable
        is_weather_unavailable = "unavailable" in weather_report.lower() or not weather_report.strip()
        
        if is_kannada:
            if is_weather_unavailable:
                weather_alerts_sect = "ಕೋರಲಾದ ದಿನಾಂಕಕ್ಕೆ ಹವಾಮಾನ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ. ಸಾಮಾನ್ಯ ನೀರಾವರಿ ವೇಳಾಪಟ್ಟಿಯನ್ನು ಅನುಸರಿಸಿ."
                irrigation_advice = (
                    "### 3. ನೀರಾವರಿ ಸಲಹೆ\n"
                    "ಕೋರಲಾದ ದಿನಾಂಕಕ್ಕೆ ಹವಾಮಾನ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ. ಸಾಮಾನ್ಯ ನೀರಾವರಿ ವೇಳಾಪಟ್ಟಿಯನ್ನು ಅನುಸರಿಸಿ."
                )
            else:
                is_heavy_rain = "Heavy Rain" in weather_report or "heavy rainfall" in weather_report or "Heavy rain" in weather_report or "ಮಳೆ" in weather_report
                if is_heavy_rain:
                    irrigation_advice = (
                        "### 3. ನೀರಾವರಿ ಸಲಹೆ\n"
                        "⚠️ **ಸಲಹೆ**: ಇಂದು ನೀರುಣಿಸಬೇಡಿ. ಹವಾಮಾನ ವರದಿಗಳು ಭಾರಿ ಮಳೆಯನ್ನು ಸೂಚಿಸುತ್ತವೆ. "
                        "ನೈಸರ್ಗಿಕವಾಗಿ ಹೊಲಕ್ಕೆ ನೀರು ಸಿಗುತ್ತದೆ. ಬೇರು ಕೊಳೆಯುವುದನ್ನು ತಪ್ಪಿಸಲು ಕೃತಕ ನೀರುಣಿಸುವುದನ್ನು ಮುಂದೂಡಿ."
                    )
                else:
                    irrigation_advice = "### 3. ನೀರಾವರಿ ಸಲಹೆ\nಬೆಳೆಯ ಅಗತ್ಯಕ್ಕೆ ಅನುಗುಣವಾಗಿ ನಿಯಮಿತ ನೀರಾವರಿಯನ್ನು ಮುಂದುವರಿಸಿ."
                weather_alerts_sect = weather_report.replace("### Weather Analysis (Local Fallback)\n", "")
                
            crop_suit_sect = agronomy_report.replace(f"### Crop Suitability (Local Fallback for {crop_name})\n", "")
            crop_suit_sect = crop_suit_sect.replace("### Crop Suitability (Local Fallback)\n", "")
            
            report = (
                "### 1. ಹವಾಮಾನ ಎಚ್ಚರಿಕೆಗಳು\n"
                f"{weather_alerts_sect}\n\n"
                "### 2. ಬೆಳೆ ಸೂಕ್ತತೆ\n"
                f"{crop_suit_sect}\n\n"
                f"{irrigation_advice}\n\n"
            )
            
            if disease_report and disease_report.strip():
                report += f"{disease_report}\n\n"
                
            report += (
                "### 4. ಅಂತಿಮ ಶಿಫಾರಸು\n"
                "ಹವಾಮಾನ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲದ ಕಾರಣ ಸಾಮಾನ್ಯ ನೀರಾವರಿ ವೇಳಾಪಟ್ಟಿಯನ್ನು ಅನುಸರಿಸಿ." if is_weather_unavailable else
                "ಸ್ಥಳೀಯ ಶಿಫಾರಸುಗಳನ್ನು ಅನುಸರಿಸಿ. ಮಳೆ ಬಂದರೆ ನೀರುಣಿಸುವುದನ್ನು ಮುಂದೂಡಿ ಮತ್ತು ಮಣ್ಣಿನ ಒಳಚರಂಡಿಯನ್ನು ಸ್ವಚ್ಛವಾಗಿಡಿ."
            )
            return report
        else:
            if is_weather_unavailable:
                weather_alerts_sect = "Weather information unavailable for the requested date. Follow normal irrigation schedules."
                irrigation_advice = (
                    "### 3. Irrigation Advice\n"
                    "Weather information unavailable for the requested date. Follow normal irrigation schedules."
                )
            else:
                is_heavy_rain = "Heavy Rain" in weather_report or "heavy rainfall" in weather_report or "Heavy rain" in weather_report
                if is_heavy_rain:
                    irrigation_advice = (
                        "### 3. Irrigation Advice\n"
                        "⚠️ **CONFLICT RESOLUTION**: Do NOT water today. Weather reports indicate heavy rainfall, "
                        "which will naturally irrigate the fields. Delay artificial watering to avoid root rot."
                    )
                else:
                    irrigation_advice = "### 3. Irrigation Advice\nProceed with regular daily irrigation based on crop needs."
                    
                weather_alerts_sect = weather_report.replace("### Weather Analysis (Local Fallback)\n", "")
                
            crop_suit_sect = agronomy_report.replace(f"### Crop Suitability (Local Fallback for {crop_name})\n", "")
            crop_suit_sect = crop_suit_sect.replace("### Crop Suitability (Local Fallback)\n", "")

            report = (
                "### 1. Weather Alerts\n"
                f"{weather_alerts_sect}\n\n"
                "### 2. Crop Suitability\n"
                f"{crop_suit_sect}\n\n"
                f"{irrigation_advice}\n\n"
            )
            
            if disease_report and disease_report.strip():
                report += f"{disease_report}\n\n"
                
            report += (
                "### 4. Final Recommendation\n"
                "Follow normal irrigation schedules as weather information is unavailable." if is_weather_unavailable else
                "Follow the local fallback recommendations. Delay watering if rainfall occurs, and ensure soil drainage is clear."
            )
            return report


    async def generate_crop_doctor_report(
        self,
        image_bytes: Optional[bytes] = None,
        language: str = "en",
        crop_name: str = "Tomato",
        disease_name: str = "Healthy",
        selected_model: str = "gemini-2.5-flash",
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        ph: Optional[float] = None
    ) -> str:
        """
        Orchestrates the crop doctor agent to analyze a leaf image, runs Weather and Agronomy
        agents if location coordinates are available, and synthesizes everything into a unified report.
        """
        # 1. Run Crop Doctor Agent
        crop_doctor_task = self.crop_doctor_agent.diagnose_disease(
            image_bytes=image_bytes,
            language=language,
            crop=crop_name,
            disease=disease_name,
            selected_model=selected_model
        )
        
        # 2. Run Weather and Agronomy agents if location coordinates exist
        run_weather = latitude is not None and longitude is not None
        tasks = [crop_doctor_task]
        task_names = ["crop_doctor"]
        
        if run_weather:
            tasks.append(self.weather_agent.analyze_weather(latitude, longitude))
            task_names.append("weather")
            
            soil_ph = ph if ph is not None else 6.5
            tasks.append(self.agronomy_agent.analyze_crop_suitability(crop_name, "Loamy", soil_ph))
            task_names.append("agronomy")
            
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        disease_report = ""
        weather_report = ""
        agronomy_report = ""
        
        for name, result in zip(task_names, results):
            if isinstance(result, Exception):
                print(f"[DEBUG] Error during Coordinator crop doctor pipeline - {name}: {result}")
            else:
                if name == "crop_doctor":
                    disease_report = result
                elif name == "weather":
                    weather_report = result
                elif name == "agronomy":
                    agronomy_report = result
                    
        # 3. If no weather/agronomy context, return disease report directly
        if not run_weather or not weather_report or not agronomy_report:
            return self.security_agent.sanitize_output(disease_report)
            
        # 4. Synthesize all reports using the selected Gemini model
        is_kannada = (language == "kn")
        synthesis_prompt = (
            "You are the Coordinator of the Smart Farming Advisor. Your goal is to synthesize the following reports "
            "into a single, cohesive, unified, and highly actionable bilingual advisory report for the farmer.\n\n"
            "--- CROP DISEASE REPORT ---\n"
            f"{disease_report}\n\n"
            "--- WEATHER REPORT ---\n"
            f"{weather_report}\n\n"
            "--- AGRONOMY REPORT ---\n"
            f"{agronomy_report}\n\n"
            "Combine these reports into the exact 15-point format below. You must merge suggestions from all reports:\n"
            "- Incorporate weather warnings (e.g. rain/humidity warning, fungal disease risk) under the 'Irrigation Advice' or 'Visible Symptoms'/'Possible Disease' if weather exacerbates it.\n"
            "- Incorporate agronomy advice (fertilizer suggestions, crop management, soil advice) under the 'Fertilizer Advice' and 'Prevention Methods' sections.\n\n"
            "Output must strictly match the following 15-point layout structure (do not add any markdown headings or bold words inside the list items):\n"
            "Crop Name: [Crop Name]\n"
            "Image Quality: [Good/Moderate/Poor]\n"
            "Visible Symptoms: [Observed Symptoms]\n"
            "Possible Disease: [Possible Disease Name or Healthy]\n"
            "Confidence Level: [High/Medium/Low]\n"
            "Severity: [Mild/Moderate/Severe or N/A]\n"
            "Causes: [Possible Causes]\n\n"
            "Immediate Actions:\n"
            "* [Bullet points]\n\n"
            "Treatment Suggestions:\n"
            "* [Bullet points]\n\n"
            "Prevention Methods:\n"
            "* [Bullet points]\n\n"
            "Irrigation Advice:\n"
            "* [Bullet points] (Adjust watering based on weather report: e.g. add rain/humidity warnings and fungal risk)\n\n"
            "Monitoring Advice:\n"
            "* [Bullet points]\n\n"
            "Fertilizer Advice:\n"
            "* [Bullet points] (Add fertilizer suggestions, soil advice, NPK recommendations)\n\n"
            "Expert Consultation Advice:\n"
            "* [Bullet points]\n\n"
            "Disclaimer:\n"
            "This is a preliminary AI-based agricultural analysis.\n\n"
        )
        
        if is_kannada:
            synthesis_prompt += (
                "Translate the entire final response output to Kannada (ಕನ್ನಡ), using Kannada titles:\n"
                "ಬೆಳೆ: [Crop Name]\n"
                "ಚಿತ್ರದ ಗುಣಮಟ್ಟ: [Good/Moderate/Poor]\n"
                "ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು: [Visible Symptoms]\n"
                "ಸಾಧ್ಯವಿರುವ ರೋಗ: [Possible Disease]\n"
                "ವಿಶ್ವಾಸಾರ್ಹತೆ: [High/Medium/Low]\n"
                "ತೀವ್ರತೆ: [Mild/Moderate/Severe or N/A]\n"
                "ಸಾಧ್ಯವಿರುವ ಕಾರಣಗಳು: [Causes]\n\n"
                "ತಕ್ಷಣದ ಕ್ರಮಗಳು:\n* [Immediate Actions]\n\n"
                "ಚಿಕಿತ್ಸೆ:\n* [Treatment Suggestions]\n\n"
                "ತಡೆಗಟ್ಟುವಿಕೆ:\n* [Prevention Methods]\n\n"
                "ನೀರಾವರಿ ಸಲಹೆ:\n* [Irrigation Advice]\n\n"
                "ಮೇಲ್ವಿಚಾರಣೆ:\n* [Monitoring Advice]\n\n"
                "ರಸಗೊಬ್ಬರ ಸಲಹೆ:\n* [Fertilizer Advice]\n\n"
                "ವೃತ್ತಿಪರ ಸಹಾಯ:\n* [Expert Consultation Advice]\n\n"
                "ಹಕ್ಕುತ್ಯಾಗ:\n"
                "This is a preliminary AI-based agricultural analysis."
            )
            
        try:
            coord_model = genai.GenerativeModel(selected_model)
            response = coord_model.generate_content(synthesis_prompt)
            final_report = response.text.strip()
        except Exception as e:
            print(f"[DEBUG] Coordinator synthesis failed: {e}. Returning unsynthesized report.")
            final_report = disease_report
            
        return self.security_agent.sanitize_output(final_report)
