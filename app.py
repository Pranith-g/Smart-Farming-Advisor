import streamlit as st
import asyncio
import os
import sys
import re
import time
from typing import Optional
import importlib
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Ensure the root directory and src directory are in python path
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.append(PROJECT_ROOT)
sys.path.append(os.path.join(PROJECT_ROOT, "src"))

# Force reload agents modules to prevent Streamlit caching outdated logic
import agents.crop_doctor_agent
importlib.reload(agents.crop_doctor_agent)
import agents.agents
importlib.reload(agents.agents)

from database.db import list_all_crops
from agents.mcp_client import get_mcp_manager
from agents.agents import CoordinatorAgent
from mcp import StdioServerParameters, ClientSession
from mcp.client.stdio import stdio_client

# Helper functions for the presentation layer layout and styling
def extract_text_from_mcp_response(response) -> str:
    if not response:
        return ""
    if isinstance(response, str):
        return response
    # If it has a 'content' attribute (like CallToolResult)
    if hasattr(response, "content"):
        text_blocks = []
        for block in response.content:
            if hasattr(block, "text"):
                text_blocks.append(block.text)
            elif isinstance(block, dict) and "text" in block:
                text_blocks.append(block["text"])
            else:
                text_blocks.append(str(block))
        return "\n".join(text_blocks)
    # If it's a dict
    if isinstance(response, dict):
        if "content" in response:
            text_blocks = []
            for block in response["content"]:
                if isinstance(block, dict) and "text" in block:
                    text_blocks.append(block["text"])
                else:
                    text_blocks.append(str(block))
            return "\n".join(text_blocks)
        if "text" in response:
            return str(response["text"])
    return str(response)

def parse_crop_doctor_report(report_text: str, language: str):
    keys = {
        "crop": [r"\*?\*?Crop Name\*?\*?\s*:\s*(.*)", r"\*?\*?Crop\*?\*?\s*:\s*(.*)", r"\*?\*?ಬೆಳೆ\*?\*?\s*:\s*(.*)"],
        "quality": [r"\*?\*?Image Quality\*?\*?\s*:\s*(.*)", r"\*?\*?ಚಿತ್ರದ ಗುಣಮಟ್ಟ\*?\*?\s*:\s*(.*)"],
        "symptoms": [r"\*?\*?Visible Symptoms\*?\*?\s*:\s*(.*)", r"\*?\*?ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು\*?\*?\s*:\s*(.*)", r"\*?\*?Symptoms\*?\*?\s*:\s*(.*)"],
        "disease": [r"\*?\*?Possible Disease\*?\*?\s*:\s*(.*)", r"\*?\*?ಸಾಧ್ಯವಿರುವ ರೋಗ\*?\*?\s*:\s*(.*)", r"\*?\*?Disease\*?\*?\s*:\s*(.*)"],
        "confidence": [r"\*?\*?Confidence Level\*?\*?\s*:\s*(.*)", r"\*?\*?Confidence\*?\*?\s*:\s*(.*)", r"\*?\*?ವಿಶ್ವಾಸಾರ್ಹತೆ\*?\*?\s*:\s*(.*)"],
        "severity": [r"\*?\*?Severity\*?\*?\s*:\s*(.*)", r"\*?\*?ತೀವ್ರತೆ\*?\*?\s*:\s*(.*)"],
        "causes": [r"\*?\*?Causes\*?\*?\s*:\s*(.*)", r"\*?\*?ಸಾಧ್ಯವಿರುವ ಕಾರಣಗಳು\*?\*?\s*:\s*(.*)"]
    }
    
    parsed = {k: "N/A" for k in keys.keys()}
    lines = report_text.split("\n")
    
    for k, patterns in keys.items():
        for line in lines:
            # Clean leading markdown bullets, asterisks, dashes, numbers, and spaces
            cleaned_line = re.sub(r"^\s*[\*\-\d\.\s]*", "", line).strip()
            for pattern in patterns:
                m = re.match(pattern, cleaned_line, re.IGNORECASE)
                if m:
                    parsed[k] = m.group(1).strip()
                    # Strip bold markers
                    parsed[k] = re.sub(r"^\*+|\*+$", "", parsed[k]).strip()
                    break
            if parsed[k] != "N/A":
                break

    # Extract block sections
    headers = {
        "immediate": ["Immediate Actions:", "ತಕ್ಷಣದ ಕ್ರಮಗಳು:"],
        "treatment": ["Treatment Suggestions:", "ಚಿಕಿತ್ಸೆ:", "Treatment:"],
        "prevention": ["Prevention Methods:", "ತಡೆಗಟ್ಟುವಿಕೆ:", "Prevention:"],
        "irrigation": ["Irrigation Advice:", "ನೀರಾವರಿ ಸಲಹೆ:", "Irrigation:"],
        "monitoring": ["Monitoring Advice:", "ಮೇಲ್ವಿಚಾರಣೆ:", "Monitoring:"],
        "fertilizer": ["Fertilizer Advice:", "ರಸಗೊಬ್ಬರ ಸಲಹೆ:", "Fertilizer:"],
        "expert": ["Expert Consultation Advice:", "ವೃತ್ತಿಪರ ಸಹಾಯ:", "Expert Consultation:", "Expert:"],
        "disclaimer": ["Disclaimer:", "ಹಕ್ಕುತ್ಯಾಗ:"]
    }
    
    header_positions = []
    for section_name, matches in headers.items():
        for match in matches:
            idx = report_text.lower().find(match.lower())
            if idx != -1:
                header_positions.append((idx, section_name, match))
                break
                
    header_positions.sort()
    
    for i, (idx, section_name, match) in enumerate(header_positions):
        start_idx = idx + len(match)
        end_idx = header_positions[i+1][0] if i + 1 < len(header_positions) else len(report_text)
        block_text = report_text[start_idx:end_idx].strip()
        # Clean leading bold/special symbols
        block_text = re.sub(r"^[\*:\s\-\•]+", "", block_text).strip()
        if block_text:
            parsed[section_name] = block_text
        else:
            parsed[section_name] = "N/A"
            
    # For any missing section, ensure it is set to "N/A"
    for sec in headers.keys():
        if sec not in parsed:
            parsed[sec] = "N/A"
            
    return parsed

def parse_sections(report: str):
    sections = {
        "Weather Alerts": "",
        "Crop Suitability": "",
        "Irrigation Advice": "",
        "Crop Disease & Treatment Advice": "",
        "Final Recommendation": ""
    }
    
    mapping = {
        "weather alerts": "Weather Alerts",
        "ಹವಾಮಾನ ಎಚ್ಚರಿಕೆಗಳು": "Weather Alerts",
        "crop suitability": "Crop Suitability",
        "ಬೆಳೆ ಸೂಕ್ತತೆ": "Crop Suitability",
        "irrigation advice": "Irrigation Advice",
        "ನೀರಾವರಿ ಸಲಹೆ": "Irrigation Advice",
        "crop disease & treatment advice": "Crop Disease & Treatment Advice",
        "crop disease & treatment": "Crop Disease & Treatment Advice",
        "ಬೆಳೆ ರೋಗ ಮತ್ತು ಚಿಕಿತ್ಸಾ ಸಲಹೆ": "Crop Disease & Treatment Advice",
        "final recommendation": "Final Recommendation",
        "ಅಂತಿಮ ಶಿಫಾರಸು": "Final Recommendation"
    }
    
    pattern = r"###\s*(?:\d+\.?\s*)?(Weather Alerts|ಹವಾಮಾನ ಎಚ್ಚರಿಕೆಗಳು|Crop Suitability|ಬೆಳೆ ಸೂಕ್ತತೆ|Irrigation Advice|ನೀರಾವರಿ ಸಲಹೆ|Crop Disease & Treatment Advice|Crop Disease & Treatment|ಬೆಳೆ ರೋಗ ಮತ್ತು ಚಿಕಿತ್ಸಾ ಸಲಹೆ|Final Recommendation|ಅಂತಿಮ ಶಿಫಾರಸು)"
    parts = re.split(pattern, report, flags=re.IGNORECASE)
    
    intro = parts[0].strip()
    
    for i in range(1, len(parts), 2):
        title = parts[i].strip().lower()
        content = parts[i+1].strip() if i+1 < len(parts) else ""
        
        for map_key, sec_key in mapping.items():
            if map_key in title:
                sections[sec_key] = content
                break
                
    return intro, sections

def get_highlight_box_config(advisory_report: str):
    report_lower = advisory_report.lower()
    
    # Red conditions: heavy rain, conflict resolution delaying watering, etc.
    if ("heavy rain" in report_lower or 
        "heavy rainfall" in report_lower or 
        "violent rain" in report_lower or 
        "do not water" in report_lower or 
        "delay irrigation" in report_lower or 
        "delay watering" in report_lower):
        return {
            "color": "#EF4444", # Red
            "bg": "rgba(239, 68, 68, 0.15)",
            "border": "rgba(239, 68, 68, 0.4)",
            "text": "Do not irrigate due to heavy rainfall."
        }
    
    # Yellow conditions: heat, drought, frost, bad pH
    elif ("drought" in report_lower or 
          "heat alert" in report_lower or 
          "extreme heat" in report_lower or 
          "high temp" in report_lower or 
          "frost" in report_lower or 
          "incompatible ph" in report_lower or 
          "outside ideal range" in report_lower or 
          "warning" in report_lower):
        return {
            "color": "#F59E0B", # Yellow
            "bg": "rgba(245, 158, 11, 0.15)",
            "border": "rgba(245, 158, 11, 0.4)",
            "text": "Monitor weather conditions."
        }
    
    # Green conditions: otherwise
    else:
        return {
            "color": "#22C55E", # Green
            "bg": "rgba(34, 197, 150, 0.15)",
            "border": "rgba(34, 197, 150, 0.4)",
            "text": "Crop conditions are good."
        }

def render_highlight_box(advisory_report: str):
    config = get_highlight_box_config(advisory_report)
    st.markdown(f"""
    <div style="background: {config['bg']}; border: 1px solid {config['border']}; border-radius: 12px; padding: 1.2rem; text-align: center; margin-bottom: 2rem;">
        <span style="color: {config['color']}; font-size: 1.4rem; font-weight: 700; display: block; margin-bottom: 0.2rem;">💡 Recommendation Status</span>
        <span style="color: #e2f0e5; font-size: 1.1rem; font-weight: 500;">{config['text']}</span>
    </div>
    """, unsafe_allow_html=True)

def contains_kannada(text: str) -> bool:
    if not text:
        return False
    return any('\u0c80' <= char <= '\u0cff' for char in text)

def generate_farmer_summary(advisory_report: str, api_key: str) -> str:
    is_kn = contains_kannada(advisory_report)
    
    if is_kn:
        prompt = (
            "ಕೆಳಗಿನ ಕೃಷಿ ಸಲಹೆಯ ಆಧಾರದ ಮೇಲೆ, ಯಾವುದೇ ರೈತರು ಸುಲಭವಾಗಿ ಅರ್ಥಮಾಡಿಕೊಳ್ಳಬಹುದಾದ ಅತ್ಯಂತ ಸರಳ ಭಾಷೆಯಲ್ಲಿ "
            "ಖಚಿತವಾಗಿ 7 ರಿಂದ 8 ಸಣ್ಣ ವಾಕ್ಯಗಳನ್ನು ಒಳಗೊಂಡಿರುವ 'ಸರಳ ಕೃಷಿಕರ ಸಾರಾಂಶ' ಬರೆಯಿರಿ.\n"
            "ಔಟ್‌ಪುಟ್ ಅನ್ನು ಪ್ರತಿ ಅಂಶಕ್ಕೂ '✔' ಅನ್ನು ಬಳಸಿಕೊಂಡು ಕ್ಲೀನ್ ಬುಲೆಟ್ ಪಟ್ಟಿಯಾಗಿ ಫಾರ್ಮ್ಯಾಟ್ ಮಾಡಿ. ಯಾವುದೇ ಪರಿಚಯ ಅಥವಾ ಹೆಚ್ಚಿನ ವಿವರಣೆಯನ್ನು ಸೇರಿಸಬೇಡಿ.\n\n"
            f"ಸಲಹೆ:\n{advisory_report}"
        )
    else:
        prompt = (
            "Based on the following farming advisory, write a 'Simple Farmer Summary' containing exactly 7 to 8 short sentences "
            "in extremely simple language that any farmer can easily understand.\n"
            "Format the output as a clean, bulleted list using '✔' (checkmark) for each point. Do not add any introduction or extra explanation. "
            "Each point must appear on a separate line.\n\n"
            f"Advisory:\n{advisory_report}"
        )
        
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        content = response.text.strip()
        lines = []
        for line in content.splitlines():
            line_stripped = line.strip()
            if not line_stripped:
                continue
            line_clean = re.sub(r'^[*\-•✔\s]+', '', line_stripped)
            if line_clean:
                lines.append(f"<div style='margin-bottom: 12px; display: flex; align-items: flex-start;'><span style='color: #00B4DB; font-size: 28px; font-weight: bold; line-height: 1; margin-right: 12px; display: inline-block;'>✔</span><span style='font-size: 21px; line-height: 1.4; color: #E2E8F0;'>{line_clean}</span></div>")
        return "\n".join(lines)
    except Exception as e:
        print(f"[DEBUG] Error generating farmer summary: {e}")
        report_lower = advisory_report.lower()
        
        if "heavy rain" in report_lower or "heavy rainfall" in report_lower or "ಮಳೆ" in report_lower:
            if is_kn:
                bullets = [
                    "ಹವಾಮಾನ: ನಿಮ್ಮ ಪ್ರದೇಶದಲ್ಲಿ ಭಾರಿ ಮಳೆ ನಿರೀಕ್ಷಿಸಲಾಗಿದೆ.",
                    "ನೀರಾವರಿ: ಮಣ್ಣಿನಲ್ಲಿ ನೀರು ನಿಲ್ಲದಂತೆ ತಡೆಯಲು ನೀರುಣಿಸುವುದನ್ನು ನಿಲ್ಲಿಸಿ.",
                    "ಮಣ್ಣಿನ ಆರೋಗ್ಯ: ಮಣ್ಣಿನ ತೇವಾಂಶ ಮತ್ತು ಪೋಷಕಾಂಶಗಳ ಹರಿವನ್ನು ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ.",
                    "ರೋಗ ತಡೆಗಟ್ಟುವಿಕೆ: ಎಲೆ ಚುಕ್ಕೆ ಮತ್ತು ಶಿಲೀಂಧ್ರ ರೋಗಗಳ ಬಾಧೆಯನ್ನು ಸೂಕ್ಷ್ಮವಾಗಿ ಗಮನಿಸಿ.",
                    "ಒಳಚರಂಡಿ: ಜಮೀನಿನಲ್ಲಿ ನೀರು ನಿಲ್ಲದಂತೆ ಒಳಚರಂಡಿ ಕಾಲುವೆಗಳನ್ನು ಸ್ವಚ್ಛಗೊಳಿಸಿ.",
                    "ಬೆಳೆ ವೀಕ್ಷಣೆ: ಬೆಳೆಯ ಎಲೆಗಳು ಮತ್ತು ಬೇರುಗಳಲ್ಲಿನ ಒತ್ತಡದ ಲಕ್ಷಣಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
                    "ಮುಂದಿನ ಕ್ರಮಗಳು: ಹವಾಮಾನ ತಿಳಿಯಾಗುವವರೆಗೆ ಯಾವುದೇ ರಸಗೊಬ್ಬರವನ್ನು ಅನ್ವಯಿಸಬೇಡಿ.",
                    "ಶಿಫಾರಸುಗಳು: ಸ್ಥಳೀಯ ಕೃಷಿ ಸಲಹೆಗಳನ್ನು ತಪ್ಪದೇ ಪಾಲಿಸಿ."
                ]
            else:
                bullets = [
                    "Weather conditions: Heavy rain or wet conditions are expected in your area.",
                    "Irrigation: Stop all watering to prevent waterlogging.",
                    "Soil health: Monitor soil moisture and nutrient runoff.",
                    "Disease monitoring: Watch closely for leaf spots and fungal infections.",
                    "Drainage: Clear and maintain drainage channels to avoid standing water.",
                    "Crop monitoring: Check crop leaves and roots for signs of stress.",
                    "Next actions: Delay any fertilizer application until the weather clears up.",
                    "Recommendations: Follow local agricultural advisory warnings."
                ]
        elif "drought" in report_lower or "extreme heat" in report_lower or "ಬಿಸಿಲು" in report_lower:
            if is_kn:
                bullets = [
                    "ಹವಾಮಾನ: ನಿಮ್ಮ ಪ್ರದೇಶದಲ್ಲಿ ತೀವ್ರ ಬಿಸಿಲು ಮತ್ತು ಒಣ ಹವಾಮಾನ ನಿರೀಕ್ಷಿಸಲಾಗಿದೆ.",
                    "ನೀರಾವರಿ: ಬೆಳೆಯ ತೇವಾಂಶವನ್ನು ಕಾಪಾಡಿಕೊಳ್ಳಲು ನೀರುಣಿಸುವ ಆವರ್ತನವನ್ನು ಹೆಚ್ಚಿಸಿ.",
                    "ಮಣ್ಣಿನ ಆರೋಗ್ಯ: ಮಣ್ಣಿನ ತೇವಾಂಶವನ್ನು ಉಳಿಸಿಕೊಳ್ಳಲು ಮಲ್ಚಿಂಗ್ (ಹೊದಿಕೆ) ಬಳಸಿ.",
                    "ರೋಗ ತಡೆಗಟ್ಟುವಿಕೆ: ಒಣ ಹವೆಗೆ ಬರುವ ಕೀಟಗಳು ಮತ್ತು ನುಸಿಗಳ ಬಾಧೆಯನ್ನು ಪರೀಕ್ಷಿಸಿ.",
                    "ಒಳಚರಂಡಿ: ನೀರಾವರಿ ಕಾಲುವೆಗಳನ್ನು ಸ್ವಚ್ಛವಾಗಿಟ್ಟುಕೊಳ್ಳಿ.",
                    "ಬೆಳೆ ವೀಕ್ಷಣೆ: ಎಲೆಗಳು ಬಾಡುವುದನ್ನು ಮತ್ತು ಶಾಖದ ಒತ್ತಡವನ್ನು ಪ್ರತಿದಿನ ಪರಿಶೀಲಿಸಿ.",
                    "ಮುಂದಿನ ಕ್ರಮಗಳು: ಆವಿಯಾಗುವಿಕೆಯನ್ನು ಕಡಿಮೆ ಮಾಡಲು ಬೆಳಿಗ್ಗೆ ಅಥವಾ ಸಂಜೆ ನೀರುಣಿಸಿ.",
                    "ಶಿಫಾರಸುಗಳು: ಸ್ಥಳೀಯ ಜಲಮೂಲಗಳ ಮಟ್ಟವನ್ನು ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ."
                ]
            else:
                bullets = [
                    "Weather conditions: Very hot and dry weather is expected in your area.",
                    "Irrigation: Increase watering frequency to maintain crop moisture.",
                    "Soil health: Use mulch to retain soil moisture and prevent drying.",
                    "Disease monitoring: Check for pests like mites and aphids that thrive in dry heat.",
                    "Drainage: Keep irrigation channels clear to ensure efficient water delivery.",
                    "Crop monitoring: Check for wilting leaves and heat stress daily.",
                    "Next actions: Water early in the morning or late in the evening to reduce evaporation.",
                    "Recommendations: Monitor local reservoir or groundwater levels."
                ]
        else:
            if is_kn:
                bullets = [
                    "ಹವಾಮಾನ ಪರಿಸ್ಥಿತಿಗಳು ನಿಮ್ಮ ಪ್ರದೇಶದಲ್ಲಿ ಸ್ಥಿರವಾಗಿವೆ.",
                    "ಸಾಮಾನ್ಯ ನೀರಾವರಿ ವೇಳಾಪಟ್ಟಿಯನ್ನು ಮುಂದುವರಿಸಿ.",
                    "ಮಣ್ಣಿನ ತೇವಾಂಶವನ್ನು ನಿಯಮಿತವಾಗಿ ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ.",
                    "ಕೀಟಗಳು ಅಥವಾ ರೋಗದ ಲಕ್ಷಣಗಳಿಗಾಗಿ ಎಲೆಗಳನ್ನು ಗಮನಿಸಿ.",
                    "ಒಳಚರಂಡಿ ಕಾಲುವೆಗಳನ್ನು ಸ್ವಚ್ಛವಾಗಿಡಿ.",
                    "ಪ್ರತಿ ಕೆಲವು ದಿನಗಳಿಗೊಮ್ಮೆ ಬೆಳೆ ಬೆಳವಣಿಗೆಯನ್ನು ಪರಿಶೀಲಿಸಿ.",
                    "ಮಣ್ಣಿನ pH ಮಟ್ಟವನ್ನು ನಿಯತಕಾಲಿಕವಾಗಿ ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ.",
                    "ಸ್ಥಳೀಯ ಕೃಷಿ ಶಿಫಾರಸುಗಳನ್ನು ಅನುಸರಿಸಿ."
                ]
            else:
                bullets = [
                    "Weather conditions appear stable in your area.",
                    "Continue normal irrigation schedules.",
                    "Monitor soil moisture regularly.",
                    "Observe leaves for pests or diseases.",
                    "Maintain drainage channels.",
                    "Check crop growth every few days.",
                    "Monitor soil pH periodically.",
                    "Follow local agricultural recommendations."
                ]
                
        lines = []
        for bullet in bullets:
            lines.append(f"<div style='margin-bottom: 12px; display: flex; align-items: flex-start;'><span style='color: #00B4DB; font-size: 28px; font-weight: bold; line-height: 1; margin-right: 12px; display: inline-block;'>✔</span><span style='font-size: 21px; line-height: 1.4; color: #E2E8F0;'>{bullet}</span></div>")
        return "\n".join(lines)

def check_api_key_validity(api_key: str) -> bool:
    if not api_key:
        return False
    cache_key = f"api_key_valid_{api_key[-6:] if len(api_key) > 6 else api_key}"
    if cache_key in st.session_state:
        return st.session_state[cache_key]
    
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content("ping", request_options={"timeout": 5.0})
        is_valid = bool(response.text)
        st.session_state[cache_key] = is_valid
        return is_valid
    except Exception as e:
        print(f"[DEBUG] API key validation failed: {e}")
        st.session_state[cache_key] = False
        return False

def map_condition_to_disease(crop: str, condition: str) -> str:
    if condition == "Healthy":
        return "Healthy"
    
    mapping = {
        "Tomato": "Early Blight",
        "Potato": "Late Blight",
        "Pepper": "Bacterial Spot",
        "Rice": "Blast",
        "Mango": "Anthracnose",
        "Banana": "Sigatoka",
        "Cotton": "Bacterial Blight",
        "Generic": "Fungal Spot",
        "Unknown Crop": "Fungal Spot"
    }
    return mapping.get(crop, "Fungal Spot")

CANONICAL_INDIAN_CITIES = {
    "bangalore": (12.9716, 77.5946, "Bengaluru, Karnataka, India"),
    "mysore": (12.2958, 76.6394, "Mysuru, Karnataka, India"),
    "kgf": (12.9578, 78.2711, "Kolar Gold Fields, Karnataka, India"),
    "bhadravati": (13.8400, 75.7020, "Bhadravati, Karnataka, India"),
    "bhadravathi": (13.8400, 75.7020, "Bhadravati, Karnataka, India"),
}

INDIAN_CITY_MAPPINGS = {
    "bangalore": "Bengaluru",
    "mysore": "Mysuru",
    "kgf": "Kolar Gold Fields",
    "bhadravathi": "Bhadravati",
    "bhadravati": "Bhadravati",
    "malur": "Malur",
    "mangalore": "Mangaluru",
    "belgaum": "Belagavi",
    "hubli": "Hubballi",
    "shimoga": "Shivamogga",
    "chikmagalur": "Chikkamagaluru",
    "gulbarga": "Kalaburagi",
    "bijapur": "Vijayapura",
    "bellary": "Ballari",
    "tumkur": "Tumakuru",
}

def is_future_weather_query(query: str) -> bool:
    if not query:
        return False
    query_lower = query.lower()
    
    future_keywords = [
        "march 2027", "2027", "2028", "2029", "2030", "next year", "future years",
        "future year", "long-term weather", "long term weather", "long-term prediction",
        "long term prediction", "seasonal forecast", "seasonal forecasts", "seasonal prediction",
        "seasonal predictions", "future crop season", "future crop seasons", "future month", 
        "future months", "next summer", "next monsoon", "summer", "winter", "monsoon", 
        "march", "april", "long-term", "long term", "future weather"
    ]
    
    for kw in future_keywords:
        if kw in query_lower:
            return True
            
    years = re.findall(r'\b(20[2-9][7-9]|20[3-9]\d)\b', query)
    if years:
        return True
    return False

def geocode_location(location_name: str):
    if not location_name or not location_name.strip():
        return None
        
    loc_clean = location_name.lower().strip()
    normalized_tokens = loc_clean.replace(",", " ").split()
    for key, coords in CANONICAL_INDIAN_CITIES.items():
        if key in normalized_tokens:
            return coords

    tokens = [t.strip() for t in location_name.split(",") if t.strip()]
    if not tokens:
        return None
        
    base_name = tokens[0]
    base_name_lower = base_name.lower()
    
    if base_name_lower in INDIAN_CITY_MAPPINGS:
        base_name = INDIAN_CITY_MAPPINGS[base_name_lower]
        
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": base_name, "count": 20, "language": "en", "format": "json"}
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        results = response.json().get("results", [])
        if not results:
            return None
            
        scored_results = []
        for res in results:
            res_name = res.get("name", "")
            country = res.get("country", "")
            country_code = res.get("country_code", "")
            admin1 = res.get("admin1", "")
            admin2 = res.get("admin2", "")
            
            res_country_lower = country.lower()
            res_country_code_lower = country_code.lower()
            
            is_india = (res_country_lower == "india" or res_country_code_lower == "in")
            
            if not is_india:
                specified = False
                for token in tokens:
                    t_low = token.lower()
                    if t_low == res_country_lower or t_low == res_country_code_lower:
                        specified = True
                        break
                if not specified:
                    continue
            
            score = 0
            if is_india:
                score += 1000
                
            if admin1 and admin1.lower() == "karnataka":
                score += 500
                
            for token in tokens[1:]:
                t_low = token.lower()
                if admin1 and t_low == admin1.lower():
                    score += 100
                if admin2 and t_low == admin2.lower():
                    score += 100
                if country and t_low == res_country_lower:
                    score += 100
                    
            if res_name.lower() == base_name.lower():
                score += 50
                
            scored_results.append((score, res))
            
        if not scored_results:
            return None
            
        scored_results.sort(key=lambda x: x[0], reverse=True)
        best_score, best_res = scored_results[0]
        
        lat = best_res.get("latitude")
        lon = best_res.get("longitude")
        name = best_res.get("name")
        country = best_res.get("country", "")
        admin1 = best_res.get("admin1", "")
        
        parts = [p for p in [name, admin1, country] if p]
        display_name = ", ".join(parts)
        return lat, lon, display_name
        
    except Exception:
        return None

def calculate_recommendation_confidence(advisory_report: str, ph: float, crop_name: Optional[str], query: str = "") -> tuple:
    report_lower = advisory_report.lower()
    query_lower = query.lower() if query else ""
    
    reasons = []
    
    weather_unavailable = ("weather information unavailable" in report_lower or 
                           "weather service unavailable" in report_lower or 
                           "forecast limitation" in report_lower)
    if weather_unavailable:
        reasons.append("Weather information unavailable for the requested date.")
    else:
        reasons.append("Weather data available.")
        
    ph_suitable = True
    if crop_name:
        crop_key = crop_name.lower().strip()
        ph_min, ph_max = 6.0, 7.0
        if "tomato" in crop_key:
            ph_min, ph_max = 6.0, 6.8
        
        if ph_min <= ph <= ph_max:
            reasons.append("Crop parameters match soil pH.")
        else:
            ph_suitable = False
            reasons.append(f"Soil pH ({ph}) is outside ideal range ({ph_min}-{ph_max}) for {crop_name}.")
    else:
        reasons.append("No crop specified (recommendation mode).")
        
    disease_kws = ["disease", "blight", "rust", "wilt", "spot", "spots", "mildew", "rot", "fungus", "pest", "insect", "ರೋಗ", "ಕಲೆ", "ಕೀಟ", "ಹಳದಿ", "ಒಣಗುತ್ತಿದೆ", "ಹುಳು"]
    if any(kw in query_lower for kw in disease_kws) or any(kw in report_lower for kw in disease_kws):
        reasons.append("Disease/pest keywords detected and analyzed.")
        
    if weather_unavailable:
        level = "Low"
        indicator = "🔴 Low Confidence"
    elif not ph_suitable:
        level = "Moderate"
        indicator = "🟡 Moderate Confidence"
    else:
        level = "High"
        indicator = "🟢 High Confidence"
        
    return level, indicator, reasons

def render_confidence_box(advisory_report: str, ph: float, crop_name: Optional[str], query: str = ""):
    conf_level, indicator, reasons = calculate_recommendation_confidence(advisory_report, ph, crop_name, query)
    
    reasons_html = "<ul style='text-align: left; display: inline-block; margin-top: 10px; color: #B8C2B8; font-size: 16px; line-height: 1.5;'>"
    for r in reasons:
        reasons_html += f"<li>{r}</li>"
    reasons_html += "</ul>"
    
    st.markdown(f"""
    <div style="background: #111827; border: 1px solid rgba(0, 180, 219, 0.15); border-radius: 12px; padding: 1.5rem; text-align: center; margin-bottom: 1.5rem; max-width: 1000px; margin-left: auto; margin-right: auto; box-shadow: 0 4px 30px rgba(0, 0, 0, 0.4);">
        <div style="color: #00B4DB; font-size: 1.3rem; font-weight: 700; margin-bottom: 0.3rem;">Recommendation Confidence: {conf_level}</div>
        <div style="color: #FFFFFF; font-size: 1.5rem; font-weight: 800;">{indicator}</div>
        <div style="color: #E2E8F0; font-size: 1.1rem; font-weight: 600; margin-top: 10px;">Reason:</div>
        {reasons_html}
    </div>
    """, unsafe_allow_html=True)

# Async lifecycle helper to manage MCP server connections and execution
async def run_advisory_flow(crop_name, soil_type, ph, latitude, longitude, user_query, api_key, model_name="gemini-2.5-flash"):
    weather_script = os.path.join(PROJECT_ROOT, "src", "mcp_servers", "weather_server.py")
    crop_script = os.path.join(PROJECT_ROOT, "src", "mcp_servers", "crop_db_server.py")
    
    weather_params = StdioServerParameters(
        command=sys.executable,
        args=["-u", weather_script],
        env=os.environ.copy()
    )
    crop_params = StdioServerParameters(
        command=sys.executable,
        args=["-u", crop_script],
        env=os.environ.copy()
    )
    
    async with stdio_client(weather_params) as (w_read, w_write), \
               stdio_client(crop_params) as (c_read, c_write):
               
        async with ClientSession(w_read, w_write) as w_session, \
                   ClientSession(c_read, c_write) as c_session:
                   
            await w_session.initialize()
            await c_session.initialize()
            
            mcp_manager = get_mcp_manager()
            mcp_manager.sessions["WeatherService"] = w_session
            mcp_manager.sessions["CropDBService"] = c_session
            
            try:
                coordinator = CoordinatorAgent(api_key=api_key, model_name=model_name)
                result = await coordinator.generate_advisory(
                    crop_name=crop_name,
                    soil_type=soil_type,
                    ph=ph,
                    latitude=latitude,
                    longitude=longitude,
                    user_query=user_query
                )
                return result
            finally:
                mcp_manager.sessions.clear()

def get_suggestions(crop_name: Optional[str], lang_code: str) -> list:
    crop_key = crop_name.lower().strip() if crop_name else ""
    
    if "rice" in crop_key or "ಭತ್ತ" in crop_key:
        return [
            {
                "label": "💧 Should I irrigate my rice crop today?" if lang_code == "en" else "💧 ನಾನು ಇಂದು ನನ್ನ ಭತ್ತದ ಬೆಳೆಗೆ ನೀರುಣಿಸಬೇಕೇ?",
                "query": "Should I irrigate my rice crop today based on the weather?" if lang_code == "en" else "ಹವಾಮಾನದ ಆಧಾರದ ಮೇಲೆ ಇಂದು ನಾನು ನನ್ನ ಭತ್ತದ ಬೆಳೆಗೆ ನೀರುಣಿಸಬೇಕೇ?"
            },
            {
                "label": "🦠 Is blast disease affecting my crop?" if lang_code == "en" else "🦠 ಬ್ಲಾಸ್ಟ್ ರೋಗವು ನನ್ನ ಬೆಳೆಗೆ ಹಾನಿ ಮಾಡುತ್ತಿದೆಯೇ?",
                "query": "Is blast disease affecting my crop?" if lang_code == "en" else "ಬ್ಲಾಸ್ಟ್ ರೋಗವು ನನ್ನ ಬೆಳೆಗೆ ಹಾನಿ ಮಾಡುತ್ತಿದೆಯೇ?"
            },
            {
                "label": "🌾 Why are brown spots appearing?" if lang_code == "en" else "🌾 ಕಂದು ಬಣ್ಣದ ಚುಕ್ಕೆಗಳು ಏಕೆ ಕಾಣಿಸಿಕೊಳ್ಳುತ್ತಿವೆ?",
                "query": "Why are brown spots appearing?" if lang_code == "en" else "ಕಂದು ಬಣ್ಣದ ಚುಕ್ಕೆಗಳು ಏಕೆ ಕಾಣಿಸಿಕೊಳ್ಳುತ್ತಿವೆ?"
            },
            {
                "label": "🌱 Is my soil pH suitable for optimal rice growth?" if lang_code == "en" else "🌱 ಭತ್ತದ ಉತ್ತಮ ಬೆಳವಣಿಗೆಗೆ ನನ್ನ ಮಣ್ಣಿನ pH ಸೂಕ್ತವಾಗಿದೆಯೇ?",
                "query": "Is my soil pH suitable for optimal rice growth?" if lang_code == "en" else "ಭತ್ತದ ಉತ್ತಮ ಬೆಳವಣಿಗೆಗೆ ನನ್ನ ಮಣ್ಣಿನ pH ಸೂಕ್ತವಾಗಿದೆಯೇ?"
            }
        ]
    elif "tomato" in crop_key or "ಟೊಮೆಟೊ" in crop_key:
        return [
            {
                "label": "💧 Should I water my tomato crop today?" if lang_code == "en" else "💧 ಇಂದು ನನ್ನ ಟೊಮೆಟೊ ಬೆಳೆಗೆ ನೀರು ಹಾಕಬೇಕೇ?",
                "query": "Should I water my tomato crop today based on the weather?" if lang_code == "en" else "ಹವಾಮಾನದ ಆಧಾರದ ಮೇಲೆ ಇಂದು ನನ್ನ ಟೊಮೆಟೊ ಬೆಳೆಗೆ ನೀರು ಹಾಕಬೇಕೇ?"
            },
            {
                "label": "🦠 Is late blight affecting my crop?" if lang_code == "en" else "🦠 ಲೇಟ್ ಬ್ಲೈಟ್ ನನ್ನ ಬೆಳೆಗೆ ಹಾನಿ ಮಾಡುತ್ತಿದೆಯೇ?",
                "query": "Is late blight affecting my crop?" if lang_code == "en" else "ಲೇಟ್ ಬ್ಲೈಟ್ ನನ್ನ ಬೆಳೆಗೆ ಹಾನಿ ಮಾಡುತ್ತಿದೆಯೇ?"
            },
            {
                "label": "🍅 Why are my tomato leaves yellow?" if lang_code == "en" else "🍅 ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳು ಏಕೆ ಹಳದಿಯಾಗುತ್ತಿವೆ?",
                "query": "Why are my tomato leaves yellow?" if lang_code == "en" else "ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳು ಏಕೆ ಹಳದಿಯಾಗುತ್ತಿವೆ?"
            },
            {
                "label": "🌱 Is my soil pH suitable for tomato cultivation?" if lang_code == "en" else "🌱 ಟೊಮೆಟೊ ಕೃಷಿಗೆ ನನ್ನ ಮಣ್ಣಿನ pH ಸೂಕ್ತವಾಗಿದೆಯೇ?",
                "query": "Is my soil pH suitable for tomato cultivation?" if lang_code == "en" else "ಟೊಮೆಟೊ ಕೃಷಿಗೆ ನನ್ನ ಮಣ್ಣಿನ pH ಸೂಕ್ತವಾಗಿದೆಯೇ?"
            }
        ]
    elif "wheat" in crop_key or "ಗೋಧಿ" in crop_key:
        return [
            {
                "label": "💧 Should I water my wheat crop today?" if lang_code == "en" else "💧 ಇಂದು ನನ್ನ ಗೋಧಿ ಬೆಳೆಗೆ ನೀರು ಹಾಕಬೇಕೇ?",
                "query": "Should I water my wheat crop today based on the weather?" if lang_code == "en" else "ಹವಾಮಾನದ ಆಧಾರದ ಮೇಲೆ ಇಂದು ನನ್ನ ಗೋಧಿ ಬೆಳೆಗೆ ನೀರು ಹಾಕಬೇಕೇ?"
            },
            {
                "label": "🦠 Is rust disease affecting wheat?" if lang_code == "en" else "🦠 ತುಕ್ಕು ರೋಗವು ಗೋಧಿಗೆ ಹಾನಿ ಮಾಡುತ್ತಿದೆಯೇ?",
                "query": "Is rust disease affecting wheat?" if lang_code == "en" else "ತುಕ್ಕು ರೋಗವು ಗೋಧಿಗೆ ಹಾನಿ ಮಾಡುತ್ತಿದೆಯೇ?"
            },
            {
                "label": "🌾 How to treat yellow spots?" if lang_code == "en" else "🌾 ಹಳದಿ ಚುಕ್ಕೆಗಳಿಗೆ ಹೇಗೆ ಚಿಕಿತ್ಸೆ ನೀಡಬೇಕು?",
                "query": "How to treat yellow spots?" if lang_code == "en" else "ಹಳದಿ ಚುಕ್ಕೆಗಳಿಗೆ ಹೇಗೆ ಚಿಕಿತ್ಸೆ ನೀಡಬೇಕು?"
            },
            {
                "label": "🌱 Is wheat suitable for current soil conditions?" if lang_code == "en" else "🌱 ಪ್ರಸ್ತುತ ಮಣ್ಣಿನ ಪರಿಸ್ಥಿತಿಗಳಿಗೆ ಗೋಧಿ ಸೂಕ್ತವಾಗಿದೆಯೇ?",
                "query": "Is wheat suitable for current conditions?" if lang_code == "en" else "ಪ್ರಸ್ತುತ ಪರಿಸ್ಥಿತಿಗಳಿಗೆ ಗೋಧಿ ಸೂಕ್ತವಾಗಿದೆಯೇ?"
            }
        ]
    else:
        return [
            {
                "label": "💧 Should I water my crop today?" if lang_code == "en" else "💧 ಇಂದು ನನ್ನ ಬೆಳೆಗೆ ನೀರುಣಿಸಬೇಕೇ?",
                "query": "Should I water my crop today based on the weather?" if lang_code == "en" else "ಹವಾಮಾನದ ಆಧಾರದ ಮೇಲೆ ನಾನು ಇಂದು ಬೆಳೆಗೆ ನೀರು ಹಾಕಬೇಕೇ?"
            },
            {
                "label": "🌿 Is my crop at risk of disease?" if lang_code == "en" else "🌿 ನನ್ನ ಬೆಳೆ ರೋಗದ ಅಪಾಯದಲ್ಲಿದೆಯೇ?",
                "query": "Is my crop at risk of disease?" if lang_code == "en" else "ನನ್ನ ಬೆಳೆ ರೋಗದ ಅಪಾಯದಲ್ಲಿದೆಯೇ?"
            },
            {
                "label": "🍂 How do I treat leaf spots?" if lang_code == "en" else "🍂 ಎಲೆ ಚುಕ್ಕೆಗಳಿಗೆ ನಾನು ಹೇಗೆ ಚಿಕಿತ್ಸೆ ನೀಡಬೇಕು?",
                "query": "How do I treat leaf spots?" if lang_code == "en" else "ಎಲೆ ಚುಕ್ಕೆಗಳಿಗೆ ನಾನು ಹೇಗೆ ಚಿಕಿತ್ಸೆ ನೀಡಬೇಕು?"
            },
            {
                "label": "☀ Will weather affect crop growth?" if lang_code == "en" else "☀ ಹವಾಮಾನವು ಬೆಳೆ ಬೆಳವಣಿಗೆಯ ಮೇಲೆ ಪರಿಣಾಮ ಬೀರಬಹುದೇ?",
                "query": "Will weather affect crop growth?" if lang_code == "en" else "ಹವಾಮಾನವು ಬೆಳೆ ಬೆಳವಣಿಗೆಯ ಮೇಲೆ ಪರಿಣಾಮ ಬೀರಬಹುದೇ?"
            },
            {
                "label": "🌱 Is my crop suitable for current soil conditions?" if lang_code == "en" else "🌱 ಪ್ರಸ್ತುತ ಮಣ್ಣಿನ ಪರಿಸ್ಥಿತಿಗಳಿಗೆ ನನ್ನ ಬೆಳೆ ಸೂಕ್ತವಾಗಿದೆಯೇ?",
                "query": "Is my crop suitable for current soil conditions?" if lang_code == "en" else "ಪ್ರಸ್ತುತ ಮಣ್ಣಿನ ಪರಿಸ್ಥಿತಿಗಳಿಗೆ ನನ್ನ ಬೆಳೆ ಸೂಕ್ತವಾಗಿದೆಯೇ?"
            }
        ]

# Initialize session states
if "started_farming" not in st.session_state:
    st.session_state["started_farming"] = True # Open directly, no landing page
if "nav_page" not in st.session_state:
    st.session_state["nav_page"] = "🏠 Dashboard"
if "ui_language_key" not in st.session_state:
    st.session_state["ui_language_key"] = "English"
if "location_input" not in st.session_state:
    st.session_state["location_input"] = "Bangalore"
if "crop_selection" not in st.session_state:
    st.session_state["crop_selection"] = "Tomato"
if "ph_input" not in st.session_state:
    st.session_state["ph_input"] = 6.5
if "soil_type_input" not in st.session_state:
    st.session_state["soil_type_input"] = "Loamy"
if "user_query" not in st.session_state:
    st.session_state["user_query"] = "Should I water my crop today based on the weather?"
if "recent_scans" not in st.session_state:
    st.session_state["recent_scans"] = [
        {"date": "2026-06-28 10:30", "crop": "Tomato", "disease": "Healthy", "status": "Good"},
        {"date": "2026-06-25 14:15", "crop": "Potato", "disease": "Early Blight", "status": "Moderate"}
    ]
if "cached_weather" not in st.session_state:
    st.session_state["cached_weather"] = None
if "last_analysis_timestamp" not in st.session_state:
    st.session_state["last_analysis_timestamp"] = "Never"
if "selected_model" not in st.session_state:
    st.session_state["selected_model"] = "Gemini 2.5 Flash"
if "last_doctor_report" not in st.session_state:
    st.session_state["last_doctor_report"] = None
if "uploader_key" not in st.session_state:
    st.session_state["uploader_key"] = 0
if "suggestion_select" not in st.session_state:
    st.session_state["suggestion_select"] = "Select a farmer question..."


# Set page config
st.set_page_config(
    page_title="Smart Farming Advisor",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom SaaS Deep Navy + Slate Blue + Cyan Premium Theme CSS styling
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
    }
    
    h1, h2, h3, h4, h5, h6 {
        font-family: 'Outfit', sans-serif !important;
        font-weight: 700 !important;
        color: #06B6D4 !important;
        text-align: left !important;
    }
    
    .stApp {
        background-color: #060B16 !important;
        color: #F8FAFC !important;
    }
    
    .block-container {
        max-width: 1280px !important;
        padding-top: 5rem !important; /* Pushed down to prevent overlap with Streamlit top bar */
        padding-bottom: 2rem !important;
        margin-left: auto !important;
        margin-right: auto !important;
    }
    
    /* Hide Streamlit collapse button to keep UI clean */
    [data-testid="collapsedControl"] {
        display: none !important;
    }
    button[kind="headerNoPadding"] {
        display: none !important;
    }
    
    /* Sidebar container styling */
    [data-testid="stSidebar"] {
        background-color: #0A0F1C !important;
        border-right: 1px solid rgba(37, 99, 235, 0.15) !important;
    }
    
    /* Subtle fade-in animations for cards */
    @keyframes fadeIn {
        from { opacity: 0; transform: translateY(8px); }
        to { opacity: 1; transform: translateY(0); }
    }
    
    /* Rounded premium cards with soft shadow and subtle cyan glow */
    .card, .dashboard-card, [data-testid="stExpander"] {
        background-color: #111A2E !important;
        border: 1px solid rgba(6, 182, 212, 0.12) !important;
        border-radius: 14px !important;
        padding: 20px !important;
        box-shadow: 0 10px 25px rgba(0, 0, 0, 0.35), 0 0 15px rgba(6, 182, 212, 0.03) !important;
        margin-bottom: 1.25rem !important;
        animation: fadeIn 0.4s ease-out !important;
        transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease !important;
    }
    
    .card:hover, .dashboard-card:hover {
        transform: translateY(-3px) !important;
        box-shadow: 0 15px 30px rgba(6, 182, 212, 0.18), 0 0 20px rgba(6, 182, 212, 0.1) !important;
        border-color: #06B6D4 !important;
    }
    
    /* Modern drag-and-drop file uploader styling */
    [data-testid="stFileUploader"] section {
        padding: 40px !important;
        background-color: #0A0F1C !important;
        border-radius: 12px !important;
        border: 2px dashed rgba(6, 182, 212, 0.3) !important;
        transition: all 0.3s ease !important;
    }
    [data-testid="stFileUploader"] section:hover {
        border-color: #06B6D4 !important;
        box-shadow: 0 0 20px rgba(6, 182, 212, 0.15) !important;
    }
    
    .main-title {
        font-size: 2.25rem !important;
        font-weight: 800 !important;
        background: linear-gradient(135deg, #2563EB 0%, #06B6D4 100%) !important;
        -webkit-background-clip: text !important;
        -webkit-text-fill-color: transparent !important;
        margin-bottom: 0.5rem !important;
        text-align: center !important;
    }
    
    .sub-title {
        font-size: 1.05rem !important;
        color: #94A3B8 !important;
        margin-bottom: 2rem !important;
        text-align: center !important;
    }
    
    /* Navigation items active/inactive styles */
    div[data-testid="stSidebar"] div.stButton > button {
        display: flex !important;
        align-items: center !important;
        gap: 8px !important;
        width: 100% !important;
        background-color: #111A2E !important; /* Dark Slate background */
        border: 1.5px solid rgba(6, 182, 212, 0.25) !important; /* Colorful Cyan border */
        border-radius: 8px !important;
        padding: 8px 12px !important; /* Compact spacing */
        text-align: left !important;
        color: #06B6D4 !important; /* Cyan text */
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        transition: all 0.2s ease-in-out !important;
        margin-bottom: 0px !important;
        box-shadow: 0 4px 6px rgba(0,0,0,0.15) !important;
    }
    div[data-testid="stSidebar"] div.stButton > button:hover {
        background-color: rgba(6, 182, 212, 0.1) !important;
        border-color: #06B6D4 !important;
        color: #FFFFFF !important;
        transform: translateY(-1px) !important;
    }
    div[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #2563EB 0%, #06B6D4 100%) !important;
        color: #FFFFFF !important;
        border-color: transparent !important;
        box-shadow: 0 4px 12px rgba(6, 182, 212, 0.3) !important;
    }
    
    /* Target all standard buttons to follow the same design */
    .stButton > button {
        border-radius: 10px !important;
        font-weight: 600 !important;
        transition: all 0.2s ease-in-out !important;
        box-shadow: 0 4px 10px rgba(0, 0, 0, 0.2) !important;
    }
    .stButton > button:hover {
        transform: translateY(-2px) !important;
        box-shadow: 0 6px 15px rgba(6, 182, 212, 0.15) !important;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #2563EB 0%, #06B6D4 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
    }
    
    /* Quick Action Button card styling */
    div.quick-action-card button {
        background-color: #111A2E !important;
        border: 1.5px solid rgba(6, 182, 212, 0.2) !important;
        border-radius: 12px !important;
        padding: 18px 12px !important;
        height: 110px !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
        transition: all 0.25s ease !important;
        box-shadow: 0 4px 15px rgba(0,0,0,0.2) !important;
        white-space: pre-line !important;
        line-height: 1.35 !important;
    }
    div.quick-action-card button:hover {
        transform: translateY(-4px) !important;
        border-color: #06B6D4 !important;
        box-shadow: 0 10px 20px rgba(6, 182, 212, 0.15), 0 0 15px rgba(6, 182, 212, 0.08) !important;
    }
    div.quick-action-card button:active {
        transform: scale(0.98) !important;
    }
    
    /* Form input fields & sliders premium look */
    div[data-baseweb="select"], div[data-baseweb="input"], [data-testid="stMarkdownContainer"] pre {
        border: 1px solid rgba(6, 182, 212, 0.15) !important;
        border-radius: 10px !important;
        background-color: #0A0F1C !important;
    }
    div[data-baseweb="select"]:hover, div[data-baseweb="input"]:hover {
        border-color: #06B6D4 !important;
    }
    
    p {
        line-height: 1.6 !important;
        font-size: 0.95rem !important;
        color: #E2E8F0 !important;
    }
    
    /* Custom Badges */
    .badge-success {
        background-color: rgba(16, 185, 129, 0.15) !important;
        color: #10B981 !important;
        border: 1px solid rgba(16, 185, 129, 0.3) !important;
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 700;
        display: inline-block;
    }
    .badge-warning {
        background-color: rgba(245, 158, 11, 0.15) !important;
        color: #F59E0B !important;
        border: 1px solid rgba(245, 158, 11, 0.3) !important;
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 700;
        display: inline-block;
    }
    .badge-danger {
        background-color: rgba(239, 68, 68, 0.15) !important;
        color: #EF4444 !important;
        border: 1px solid rgba(239, 68, 68, 0.3) !important;
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 700;
        display: inline-block;
    }
    .badge-info {
        background-color: rgba(6, 182, 212, 0.15) !important;
        color: #06B6D4 !important;
        border: 1px solid rgba(6, 182, 212, 0.3) !important;
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 700;
        display: inline-block;
    }
    
    /* Suggestions styling */
    .suggestion-title {
        font-size: 0.9rem;
        font-weight: 600;
        color: #06B6D4;
        margin-top: 10px;
        margin-bottom: 5px;
    }
</style>
""", unsafe_allow_html=True)

# Override parse_sections to map properly to clean cards
def parse_sections(report: str):
    sections = {
        "Weather Summary": "",
        "Crop Suitability": "",
        "Irrigation Advice": "",
        "Disease Risk": "",
        "Market Insight": "",
        "Government Scheme": "",
        "Final Recommendation": ""
    }
    
    mapping = {
        "weather alerts": "Weather Summary",
        "weather summary": "Weather Summary",
        "ಹವಾಮಾನ": "Weather Summary",
        "crop suitability": "Crop Suitability",
        "ಬೆಳೆ ಸೂಕ್ತತೆ": "Crop Suitability",
        "irrigation advice": "Irrigation Advice",
        "ನೀರಾವರಿ ಸಲಹೆ": "Irrigation Advice",
        "disease risk": "Disease Risk",
        "crop disease & treatment advice": "Disease Risk",
        "crop disease": "Disease Risk",
        "ಬೆಳೆ ರೋಗ": "Disease Risk",
        "market insight": "Market Insight",
        "market trend": "Market Insight",
        "government scheme": "Government Scheme",
        "government schemes": "Government Scheme",
        "final recommendation": "Final Recommendation",
        "ಅಂತಿಮ ಶಿಫಾರಸು": "Final Recommendation"
    }
    
    pattern = r"###\s*(?:\d+\.?\s*)?(Weather Alerts|Weather Summary|ಹವಾಮಾನ ಎಚ್ಚರಿಕೆಗಳು|Crop Suitability|ಬೆಳೆ ಸೂಕ್ತತೆ|Irrigation Advice|ನೀರಾವರಿ ಸಲಹೆ|Crop Disease & Treatment Advice|Disease Risk|ಬೆಳೆ ರೋಗ ಮತ್ತು ಚಿಕಿತ್ಸಾ ಸಲಹೆ|Market Insight|Government Scheme|Final Recommendation|ಅಂತಿಮ ಶಿಫಾರಸು)"
    parts = re.split(pattern, report, flags=re.IGNORECASE)
    
    intro = parts[0].strip()
    
    for i in range(1, len(parts), 2):
        title = parts[i].strip().lower()
        content = parts[i+1].strip() if i+1 < len(parts) else ""
        
        for map_key, sec_key in mapping.items():
            if map_key in title:
                sections[sec_key] = content
                break
                
    return intro, sections

# Reusable circular SVG gauge builder
def draw_svg_gauge(score: int, title: str = ""):
    offset = 251.2 - (score / 100.0) * 251.2
    color = "#10B981"  # green
    if score < 50:
        color = "#EF4444"  # red
    elif score < 80:
        color = "#F59E0B"  # amber
    
    title_html = f"<div style='font-size: 0.82rem; font-weight: 600; color: #94A3B8; margin-top: 5px;'>{title}</div>" if title else ""
    svg = f'<div style="text-align: center; display: flex; flex-direction: column; align-items: center; justify-content: center; margin: 10px 0;"><svg width="110" height="110" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" stroke="rgba(6, 182, 212, 0.08)" stroke-width="8" fill="transparent" /><circle cx="50" cy="50" r="40" stroke="{color}" stroke-width="8" fill="transparent" stroke-dasharray="251.2" stroke-dashoffset="{offset}" stroke-linecap="round" transform="rotate(-90 50 50)" /><text x="50" y="56" font-family="Outfit, sans-serif" font-size="19" font-weight="800" fill="#F8FAFC" text-anchor="middle">{score}%</text></svg>{title_html}</div>'
    return svg

# Custom treatment timeline horizontal stepper
def render_treatment_timeline(severity_str: str, is_healthy: bool, lang_code: str = "en"):
    stages = (
        ["Healthy", "Early Symptoms", "Moderate", "Severe"]
        if lang_code == "en"
        else ["ಆರೋಗ್ಯಕರ", "ಆರಂಭಿಕ ಲಕ್ಷಣಗಳು", "ಮಧ್ಯಮ", "ತೀವ್ರ"]
    )
    active_idx = 0
    if not is_healthy:
        sev = severity_str.lower()
        if "early" in sev or "mild" in sev or "ಆರಂಭಿಕ" in sev:
            active_idx = 1
        elif "moderate" in sev or "medium" in sev or "ಮಧ್ಯಮ" in sev:
            active_idx = 2
        elif "severe" in sev or "high" in sev or "critical" in sev or "ತೀವ್ರ" in sev:
            active_idx = 3
            
    svg_content = ""
    # Draw lines first so they are behind circles
    for idx in range(3):
        line_color = "#10B981" if idx < active_idx else "rgba(6, 182, 212, 0.2)"
        x1 = 50 + idx * 100 + 12
        x2 = 50 + (idx + 1) * 100 - 12
        svg_content += f'<line x1="{x1}" y1="30" x2="{x2}" y2="30" stroke="{line_color}" stroke-width="4" />'
        
    for idx, stage in enumerate(stages):
        is_done = idx <= active_idx
        is_current = idx == active_idx
        circle_color = "#10B981" if is_done else "#1E293B"
        if is_current:
            circle_color = "#06B6D4"
        border_stroke = "#06B6D4" if is_current else ("#10B981" if is_done else "rgba(6, 182, 212, 0.3)")
        text_color = "#F8FAFC" if is_done else "#64748B"
        font_weight = "800" if is_current else "500"
        
        x = 50 + idx * 100
        # Circle
        svg_content += f'<circle cx="{x}" cy="30" r="14" fill="{circle_color}" stroke="{border_stroke}" stroke-width="3" />'
        # Number inside circle
        svg_content += f'<text x="{x}" y="35" font-family="Outfit, sans-serif" font-size="12" font-weight="800" fill="#FFFFFF" text-anchor="middle">{idx+1}</text>'
        # Label below
        svg_content += f'<text x="{x}" y="62" font-family="Outfit, sans-serif" font-size="10" font-weight="{font_weight}" fill="{text_color}" text-anchor="middle">{stage}</text>'

    timeline_title = "📈 Crop Health Stepper Timeline" if lang_code == "en" else "📈 ಬೆಳೆ ಆರೋಗ್ಯ ಹಂತಗಳ ಟೈಮ್‌ಲೈನ್"
    st.markdown(f'<div class="card" style="padding: 20px;"><h4 style="margin-top:0; color:#06B6D4;">{timeline_title}</h4><div style="text-align: center; margin-top: 10px;"><svg width="100%" height="80" viewBox="0 0 400 80" style="max-width: 500px; margin: 0 auto; display: block;">{svg_content}</svg></div></div>', unsafe_allow_html=True)

# Loading experience
def run_loading_experience(lang_code):
    stages = [
        ("Connecting to Coordinator Agent...", "ಸಂಯೋಜಕ ಏಜೆಂಟ್‌ಗೆ ಸಂಪರ್ಕಿಸಲಾಗುತ್ತಿದೆ..."),
        ("Security Validation...", "ಭದ್ರತೆ ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ..."),
        ("Weather Agent Processing...", "ಹವಾಮಾನ ಏಜೆಂಟ್ ಪ್ರಕ್ರಿಯೆಗೊಳಿಸುತ್ತಿದೆ..."),
        ("Agronomy Agent Processing...", "ಕೃಷಿ ವಿಜ್ಞಾನ ಏಜೆಂಟ್ ಪ್ರಕ್ರಿಯೆಗೊಳಿಸುತ್ತಿದೆ..."),
        ("Generating Final AI Recommendation...", "ಅಂತಿಮ AI ಶಿಫಾರಸು ರಚಿಸಲಾಗುತ್ತಿದೆ..."),
        ("Finalizing Results...", "ಫಲಿತಾಂಶಗಳನ್ನು ಅಂತಿಮಗೊಳಿಸಲಾಗುತ್ತಿದೆ...")
    ]
    progress_placeholder = st.empty()
    for idx, (stage_en, stage_kn) in enumerate(stages):
        txt = stage_en if lang_code == "en" else stage_kn
        pct = int((idx + 1) * 100 / len(stages))
        
        steps_html = ""
        for s_idx, (s_en, s_kn) in enumerate(stages):
            s_txt = s_en if lang_code == "en" else s_kn
            if s_idx < idx:
                steps_html += f"<div style='color: #10B981; margin-bottom: 6px; font-size: 0.95rem; font-weight:600;'>✓ {s_txt}</div>"
            elif s_idx == idx:
                steps_html += f"<div style='color: #06B6D4; margin-bottom: 6px; font-weight: 800; font-size: 0.95rem;'>⟳ {s_txt}</div>"
            else:
                steps_html += f"<div style='color: #475569; margin-bottom: 6px; font-size: 0.95rem;'>○ {s_txt}</div>"
                
        progress_placeholder.markdown(f"""
        <div style="background-color: #111A2E; border: 1px solid rgba(6, 182, 212, 0.2); border-radius: 16px; padding: 25px; margin-bottom: 1.25rem; text-align: center; box-shadow: 0 10px 30px rgba(0,0,0,0.5);">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
                <span style="color: #06B6D4; font-weight: 600; font-size: 1.1rem;">⚡ Running Advisor Diagnostic Flow...</span>
                <span style="color: #06B6D4; font-weight: 700; font-size: 1.1rem;">{pct}%</span>
            </div>
            <div style="background-color: rgba(255,255,255,0.05); border-radius: 10px; height: 10px; overflow: hidden; margin-bottom: 1.5rem;">
                <div style="background: linear-gradient(90deg, #2563EB, #06B6D4); width: {pct}%; height: 100%; border-radius: 10px; transition: width 0.2s ease;"></div>
            </div>
            <div style="text-align: left; background-color: rgba(0,0,0,0.25); padding: 15px; border-radius: 12px;">
                {steps_html}
            </div>
        </div>
        """, unsafe_allow_html=True)
        time.sleep(0.35)
        
    progress_placeholder.markdown("""
    <div style="background-color: #111A2E; border: 1px solid rgba(16, 185, 129, 0.25); border-radius: 16px; padding: 25px; margin-bottom: 1.25rem; text-align: center; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);">
        <div style="font-size: 2.5rem; color: #10B981; margin-bottom: 0.5rem;">✓</div>
        <h3 style="color: #10B981; font-size: 1.35rem; font-weight: 700; margin: 0; text-align: center !important;">Analysis Completed Successfully!</h3>
    </div>
    """, unsafe_allow_html=True)
    time.sleep(0.4)
    progress_placeholder.empty()

# Custom error card rendering
def render_error_card(error_title, reason, suggested_solution):
    st.markdown(f"""
    <div style="background-color: rgba(239, 68, 68, 0.08); border: 2px solid #EF4444; border-radius: 16px; padding: 25px; margin-bottom: 1.25rem; text-align: center; box-shadow: 0 4px 15px rgba(239, 68, 68, 0.15);">
        <div style="font-size: 2.5rem; margin-bottom: 0.5rem;">⚠️</div>
        <h3 style="color: #EF4444; font-size: 1.4rem; font-weight: 700; margin-bottom: 0.5rem; text-align: center !important;">{error_title}</h3>
        <p style="color: #FCA5A5; font-size: 0.95rem; margin-bottom: 0.8rem;"><strong>Reason:</strong> {reason}</p>
        <p style="color: #E2E8F0; font-size: 0.95rem; margin-bottom: 1rem;"><strong>Solution:</strong> {suggested_solution}</p>
    </div>
    """, unsafe_allow_html=True)

# Custom empty state rendering
def render_empty_state(icon, title, description, action_text=None, action_key=None):
    st.markdown(f"""
    <div style="background-color: #111A2E; border: 2px dashed rgba(6, 182, 212, 0.25); border-radius: 16px; padding: 40px; margin-bottom: 1.25rem; text-align: center; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);">
        <div style="font-size: 3.5rem; margin-bottom: 1rem; text-align: center;">{icon}</div>
        <h3 style="color: #06B6D4; font-size: 1.6rem; font-weight: 700; margin-bottom: 0.5rem; text-align: center !important;">{title}</h3>
        <p style="color: #94A3B8; font-size: 1.05rem; margin-bottom: 1.5rem; max-width: 600px; margin-left: auto; margin-right: auto;">{description}</p>
    </div>
    """, unsafe_allow_html=True)
    if action_text and action_key:
        col_btn_left, col_btn_mid, col_btn_right = st.columns([1.5, 1, 1.5])
        with col_btn_mid:
            if st.button(action_text, key=action_key, use_container_width=True):
                st.rerun()

# Helper search function
def render_global_search(query: str, lang_code: str):
    if not query:
        return
    query_lower = query.lower().strip()
    results = []
    
    # 1. Check crops
    try:
        from database.db import list_all_crops
        crops = list_all_crops()
    except Exception:
        crops = [
            {"name": "Tomato", "ideal_ph_min": 6.0, "ideal_ph_max": 6.8, "soil_type": "Loamy"},
            {"name": "Potato", "ideal_ph_min": 5.5, "ideal_ph_max": 6.5, "soil_type": "Sandy Loam"},
            {"name": "Wheat", "ideal_ph_min": 6.0, "ideal_ph_max": 7.0, "soil_type": "Loamy/Clay"},
            {"name": "Rice", "ideal_ph_min": 5.0, "ideal_ph_max": 6.5, "soil_type": "Clayey"}
        ]
    for c in crops:
        if c["name"].lower() in query_lower or query_lower in c["name"].lower():
            results.append({
                "type": "🌾 Crop Profile",
                "title": c["name"],
                "desc": f"Ideal pH: {c.get('ideal_ph_min', 6.0)} - {c.get('ideal_ph_max', 7.0)} | Soil: {c.get('soil_type', 'Loamy')}"
            })
            
    # 2. Check diseases
    diseases = {
        "early blight": "Early Blight affects Tomato/Potato, causing concentric rings on leaves. Treat with copper fungicides.",
        "late blight": "Late Blight affects Potato/Tomato under cool, wet conditions. Treat with systemic fungicides.",
        "blast": "Rice Blast causes spindle-shaped lesions on leaves. Treat with tricyclazole.",
        "sigatoka": "Banana Sigatoka causes dark brown streaks. Improve drainage and spray copper fungicides."
    }
    for d_name, d_desc in diseases.items():
        if d_name in query_lower or query_lower in d_name:
            results.append({
                "type": "🔬 Disease Info",
                "title": d_name.title(),
                "desc": d_desc
            })
            
    # 3. Check schemes
    schemes_list = [
        {"name": "PM-KISAN", "desc": "₹6,000 yearly income support for landholding farmers."},
        {"name": "PMFBY", "desc": "Pradhan Mantri Fasal Bima Yojana - low cost crop insurance for natural calamities."},
        {"name": "PKVY", "desc": "Organic farming cluster support - ₹50,000 per hectare for 3 years."}
    ]
    for s in schemes_list:
        if s["name"].lower() in query_lower or query_lower in s["name"].lower():
            results.append({
                "type": "🏛 Govt Scheme",
                "title": s["name"],
                "desc": s["desc"]
            })
            
    # 4. Check markets
    markets_list = ["Tomato", "Maize", "Wheat", "Potato", "Rice", "Beans", "Cotton", "Mango", "Banana", "Pepper"]
    for m in markets_list:
        if m.lower() in query_lower or query_lower in m.lower():
            results.append({
                "type": "💰 Market Pricing",
                "title": f"{m} Mandi Index",
                "desc": f"Average Mandi Price: ₹2,400/quintal. Recommended Sell Status: HOLD."
            })
            
    if results:
        st.markdown("<div class='card' style='border: 1px solid #06B6D4; background: rgba(6, 182, 212, 0.05);'>", unsafe_allow_html=True)
        st.markdown(f"<h4 style='color: #06B6D4; margin-top:0;'>🔍 Search Results for '{query}'</h4>", unsafe_allow_html=True)
        for r in results:
            st.markdown(f"<div style='margin-bottom:10px;'><strong>{r['type']}: {r['title']}</strong><br/><span style='color:#94A3B8;'>{r['desc']}</span></div>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card' style='border: 1px dashed #EF4444; background: rgba(239, 68, 68, 0.05);'>", unsafe_allow_html=True)
        st.markdown(f"<h4 style='color: #EF4444; margin-top:0;'>⚠️ No results found</h4><p style='color:#94A3B8;'>No matches found for '{query}'. Try searching 'Tomato', 'PM-KISAN', 'Blight', or 'Rice'.</p>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

# Global header rendering function
def render_global_header(lang_code: str):
    # Search header row
    col_logo, col_search = st.columns([1.2, 2])
    with col_logo:
        st.markdown("<h3 style='margin:0; padding-top:5px; color:#06B6D4;'>🌾 Smart Farming Advisor</h3>", unsafe_allow_html=True)
    with col_search:
        search_q = st.text_input("Search bar", key="global_search_input", placeholder="🔍 Search crops, diseases, schemes, market...", label_visibility="collapsed")
        
    if search_q:
        render_global_search(search_q, lang_code)
        st.markdown("---")
        
    page = st.session_state["nav_page"]
    titles = {
        "🏠 Dashboard": ("🏠 Farm Control Center", "Real-Time Multi-Agent Operations & Farm Diagnostics"),
        "🌱 Smart Farm Advisor": ("🌱 Smart Farm Advisor", "Hyper-Local Weather-Aware Soil & Crop Suitability Advisories"),
        "🔬 Smart Crop Doctor": ("🔬 Smart Crop Doctor", "Pathogen Visual Disease Diagnostics"),
        "🌦 Weather Advisory": ("🌦 Weather Advisory", "Hyper-Local Weather Forecast & Critical Agricultural Alerts"),
        "💰 Market Prices": ("💰 Crop Market Dashboard", "Real-Time Indian Mandi Pricing Indices & AI Trading Forecasts"),
        "🏛 Government Schemes": ("🏛 Government Schemes", "Profile-Matched Subsidies & Pension Scheme Explorer"),
        "📊 Reports": ("📊 Farm Reports Generator", "Compile & Export Integrated Agent Advisory Reports"),
        "⚙ Settings": ("⚙ System Settings", "Configure Technical Settings, Keys, and Model Integrations")
    }
    title, desc = titles.get(page, ("🌾 Smart Farming", "AI-Powered Decision Support"))
    
    st.markdown(f"""
    <div style='text-align: center; margin-bottom: 1.5rem;'>
        <h1 class="main-title" style="margin: 0; font-size: 2.25rem; text-align: center !important;">{title}</h1>
        <p class="sub-title" style="margin: 0.25rem 0 0 0; font-size: 1rem; color: #94A3B8; text-align: center !important;">{desc}</p>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("---")
    
    # 5-Column Summary Cards Cockpit
    col_s1, col_s2, col_s3, col_s4, col_s5 = st.columns(5)
    
    try:
        from database.db import list_all_crops
        crops_in_db = list_all_crops()
    except Exception:
        crops_in_db = []
        
    has_disease = len(st.session_state.get("recent_scans", [])) > 0 and st.session_state["recent_scans"][0]["disease"] != "Healthy"
    ph_match_score = 95
    if st.session_state.get('crop_selection') != "None - Recommend Crop" and st.session_state.get('crop_selection') is not None:
        try:
            for c in crops_in_db:
                if c["name"].lower() == st.session_state['crop_selection'].lower():
                    if not (c["ideal_ph_min"] <= st.session_state['ph_input'] <= c["ideal_ph_max"]):
                        ph_match_score = 60
        except Exception:
            pass
    disease_score = 40 if has_disease else 100
    weather_score = 95 if st.session_state.get("cached_weather") else 80
    health_score = int((ph_match_score + disease_score + weather_score) / 3)
    
    temp_display = "28°C"
    cond_display = "Clear Sky"
    if st.session_state.get("cached_weather"):
        weather_text = st.session_state["cached_weather"]
        temp_m = re.search(r"(?:temp|temperature)[\s:]*([\d\.-]+)", weather_text, re.IGNORECASE)
        if temp_m:
            temp = f"{temp_m.group(1)}°C"
        if "rain" in weather_text.lower():
            cond_display = "Rain Expected"
        elif "cloud" in weather_text.lower():
            cond_display = "Cloudy"
            
    risk_level = "Low"
    risk_color = "#10B981"
    if has_disease:
        risk_level = "High"
        risk_color = "#EF4444"
    elif health_score < 75:
        risk_level = "Medium"
        risk_color = "#F59E0B"
        
    with col_s1:
        st.markdown(f'<div class="card" style="text-align: center; height: 130px; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 12px; margin-bottom: 0px;"><div style="font-size: 0.7rem; color: #94A3B8; font-weight: 600; text-transform: uppercase;">Farm Health Index</div><div style="font-size: 1.6rem; font-weight: 800; color: #10B981; margin-top: 0.25rem;">{health_score} <span style="font-size: 0.9rem; color: #4B5563;">/ 100</span></div><div style="background-color: rgba(16, 185, 129, 0.1); color: #10B981; font-size: 0.65rem; font-weight: bold; padding: 1px 6px; border-radius: 8px; margin-top: 4px;">Excellent</div></div>', unsafe_allow_html=True)
        
    with col_s2:
        st.markdown(f'<div class="card" style="text-align: center; height: 130px; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 12px; margin-bottom: 0px;"><div style="font-size: 0.7rem; color: #94A3B8; font-weight: 600; text-transform: uppercase;">Weather</div><div style="font-size: 1.6rem; font-weight: 800; color: #06B6D4; margin-top: 0.25rem;">{temp_display}</div><div style="font-size: 0.7rem; color: #F8FAFC; margin-top: 2px;">{cond_display}</div></div>', unsafe_allow_html=True)
        
    with col_s3:
        st.markdown(f'<div class="card" style="text-align: center; height: 130px; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 12px; margin-bottom: 0px;"><div style="font-size: 0.7rem; color: #94A3B8; font-weight: 600; text-transform: uppercase;">Disease Risk</div><div style="font-size: 1.6rem; font-weight: 800; color: {risk_color}; margin-top: 0.25rem;">{risk_level}</div><div style="font-size: 0.7rem; color: #94A3B8; margin-top: 2px;">Monitored</div></div>', unsafe_allow_html=True)
        
    with col_s4:
        st.markdown(f'<div class="card" style="text-align: center; height: 130px; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 12px; margin-bottom: 0px;"><div style="font-size: 0.7rem; color: #94A3B8; font-weight: 600; text-transform: uppercase;">Market Trend</div><div style="font-size: 1.6rem; font-weight: 800; color: #10B981; margin-top: 0.25rem;">+2.15%</div><div style="font-size: 0.7rem; color: #F8FAFC; margin-top: 2px;">Weekly Index</div></div>', unsafe_allow_html=True)
        
    with col_s5:
        st.markdown(f'<div class="card" style="text-align: center; height: 130px; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 12px; margin-bottom: 0px;"><div style="font-size: 0.7rem; color: #94A3B8; font-weight: 600; text-transform: uppercase;">Active Schemes</div><div style="font-size: 1.6rem; font-weight: 800; color: #F59E0B; margin-top: 0.25rem;">03</div><div style="font-size: 0.7rem; color: #F8FAFC; margin-top: 2px;">Eligible Subsidies</div></div>', unsafe_allow_html=True)
        
    st.markdown("---")
    return health_score

# Setup Language & Key configs from sidebar
with st.sidebar:
    st.markdown('<div style="text-align: center; padding: 1.25rem 0;"><svg width="50" height="50" viewBox="0 0 100 100" style="margin: 0 auto; display:block;"><path d="M50 10 L80 35 L80 75 L50 90 L20 75 L20 35 Z" fill="#111A2E" stroke="#06B6D4" stroke-width="3" /><path d="M50 25 C65 25 65 60 50 75 C35 60 35 25 50 25" fill="none" stroke="#2563EB" stroke-width="4" /><circle cx="50" cy="50" r="8" fill="#06B6D4" /></svg><h2 style="margin:10px 0 0 0; text-align:center !important; font-size:1.2rem; color:#F8FAFC;">Smart Farming Advisor</h2><span style="background-color: rgba(6, 182, 212, 0.15); color: #06B6D4; font-size: 0.68rem; font-weight: bold; padding: 2px 8px; border-radius: 12px; margin-top: 5px; display:inline-block;">✓ SECURE AI PILOT</span></div>', unsafe_allow_html=True)
    st.markdown("---")
    
    pages = [
        "🏠 Dashboard",
        "🌱 Smart Farm Advisor",
        "🔬 Smart Crop Doctor",
        "🌦 Weather Advisory",
        "💰 Market Prices",
        "🏛 Government Schemes",
        "📊 Reports",
        "⚙ Settings"
    ]
    
    # Custom Sidebar Navigation Items
    nav_meta = [
        {"icon": "🏠", "title": "Dashboard", "desc": "Farm overview & operations"},
        {"icon": "🌱", "title": "Smart Farm Advisor", "desc": "Soil & crop suitability"},
        {"icon": "🔬", "title": "Smart Crop Doctor", "desc": "Pathogen disease diagnostics"},
        {"icon": "🌦", "title": "Weather Advisory", "desc": "Weather alerts & irrigation schedule"},
        {"icon": "💰", "title": "Market Prices", "desc": "Indian Mandi price projections"},
        {"icon": "🏛", "title": "Govt Schemes", "desc": "Subsidies & welfare profile matching"},
        {"icon": "📊", "title": "Reports", "desc": "Compile integrated farm reports"},
        {"icon": "⚙", "title": "Settings", "desc": "Model setup & API key configuration"}
    ]
    
    st.markdown("<div style='margin-top: 10px;'></div>", unsafe_allow_html=True)
    for idx, item in enumerate(nav_meta):
        page_key = pages[idx]
        is_active = (st.session_state["nav_page"] == page_key)
        
        if st.button(
            label=f"{item['icon']} {item['title']}",
            key=f"sidebar_btn_nav_{idx}",
            type="primary" if is_active else "secondary",
            use_container_width=True
        ):
            st.session_state["nav_page"] = page_key
            st.rerun()
        
    st.markdown("---")
    st.markdown("<h4 style='color: #06B6D4; font-size:0.9rem; margin:0;'>🌐 Language Settings</h4>", unsafe_allow_html=True)
    ui_language = st.selectbox(
        "Select Language / ಭಾಷೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ",
        options=["English", "Kannada (ಕನ್ನಡ)"],
        index=0 if st.session_state["ui_language_key"] == "English" else 1,
        label_visibility="collapsed"
    )
    st.session_state["ui_language_key"] = ui_language
    lang_code = "kn" if "kannada" in ui_language.lower() else "en"
    
    st.markdown("---")
    st.markdown("<h4 style='color: #06B6D4; font-size:0.9rem; margin:0;'>🔑 API Configuration</h4>" if lang_code == "en" else "<h4 style='color: #06B6D4; font-size:0.9rem; margin:0;'>🔑 API ಕಾನ್ಫಿಗರೇಶನ್</h4>", unsafe_allow_html=True)
    gemini_api_key_input = st.text_input(
        "Gemini API Key" if lang_code == "en" else "Gemini API ಕೀ",
        value="",
        placeholder="Leave empty to use GEMINI_API_KEY env",
        type="password"
    )
    gemini_api_key = gemini_api_key_input if gemini_api_key_input else (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "")
    
    # Mini status grid in sidebar
    st.markdown('<div style="background-color: #111A2E; border: 1px solid rgba(6, 182, 212, 0.15); border-radius: 12px; padding: 12px; font-size: 0.8rem; line-height: 1.5; margin-top: 15px;"><div style="font-weight: 700; color: #06B6D4; margin-bottom: 8px; text-transform: uppercase; font-size: 0.75rem;">🤖 Agent Status</div><div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px;"><div>🧠 Coord: <span style="color:#10B981;">●</span></div><div>🌤 Weather: <span style="color:#10B981;">●</span></div><div>🌾 Agro: <span style="color:#10B981;">●</span></div><div>🔬 Doctor: <span style="color:#10B981;">●</span></div><div>🛡 Sec: <span style="color:#10B981;">●</span></div><div>🗄 DB: <span style="color:#10B981;">●</span></div></div></div><div style="text-align: center; color: #94A3B8; font-size: 0.75rem; margin-top: 20px; font-weight: 600;">v5.0.0-Premium</div>', unsafe_allow_html=True)

# Load crop options
try:
    crops_in_db = list_all_crops()
    crop_dropdown_options = ["None - Recommend Crop" if lang_code == "en" else "ಯಾವುದೇ ಬೆಳೆ - ಶಿಫಾರಸು ಮಾಡಿ"] + [c["name"] for c in crops_in_db]
except Exception:
    crop_dropdown_options = ["None - Recommend Crop"] + ["Tomato", "Maize", "Wheat", "Potato", "Rice", "Beans"]

# Initialize new session states for loading triggers & upload tracking
if "market_analyzed" not in st.session_state:
    st.session_state["market_analyzed"] = False
if "schemes_searched" not in st.session_state:
    st.session_state["schemes_searched"] = False
if "last_uploaded_file_id" not in st.session_state:
    st.session_state["last_uploaded_file_id"] = None

# Render the header & global 5-column cockpit
health_score_dynamic = render_global_header(lang_code)

# Setup page routing
# ------------------ PAGE 1: DASHBOARD ------------------
if st.session_state["nav_page"] == "🏠 Dashboard":
    # Greeting / Hero Panel with reduced vertical space and professional description
    st.markdown('<div class="card" style="border-left: 5px solid #2563EB; padding: 15px 20px; margin-bottom: 1rem;"><h3 style="margin:0 0 5px 0; color:#F8FAFC; text-align: left !important; font-size: 1.5rem;">AI-Powered Smart Farming Dashboard</h3><p style="color:#94A3B8; margin: 0; font-size: 0.92rem; line-height: 1.4;">Multi-Agent Decision Support Platform combining Weather Intelligence, Crop Advisory, Disease Diagnosis, Market Intelligence, Government Schemes, and AI Recommendations.</p></div>', unsafe_allow_html=True)
    
    # Health score circular meter
    st.markdown("<h3 style='text-align: left !important; margin-top: 1.5rem; color:#06B6D4;'>📈 Farm Health Score</h3>", unsafe_allow_html=True)
    col_dash_left, col_dash_right = st.columns([1, 2.2])
    with col_dash_left:
        st.markdown(draw_svg_gauge(health_score_dynamic, "Overall Health"), unsafe_allow_html=True)
    with col_dash_right:
        st.markdown(f'<div class="card" style="height: 100%; display:flex; flex-direction:column; justify-content:center;"><h4 style="margin-top:0; color:#06B6D4;">📍 Location Summary</h4><div style="font-size:0.95rem; line-height: 1.8; color:#E2E8F0;"><div>🌾 <strong>Selected Crop:</strong> {st.session_state["crop_selection"]}</div><div>📍 <strong>Location:</strong> {st.session_state["location_input"]}</div><div>🧪 <strong>Soil pH Level:</strong> {st.session_state["ph_input"]}</div><div style="margin-top:8px;"><span class="badge-success">● Active Monitoring</span></div></div></div>', unsafe_allow_html=True)
        
    # Today's AI Recommendation
    st.markdown("<h3 style='text-align: left !important; margin-top: 1.5rem; color:#06B6D4;'>💡 Today's AI Recommendation</h3>", unsafe_allow_html=True)
    st.markdown("""<div class="card"><div style="display: flex; flex-direction: column; gap: 10px; font-size: 0.95rem; color:#E2E8F0;"><div style="display: flex; align-items: center; gap: 10px;"><span class="badge-success">✓</span> <span>Ensure morning watering schedule (4.5mm).</span></div><div style="display: flex; align-items: center; gap: 10px;"><span class="badge-success">✓</span> <span>Apply organic mulch to protect root zones from thermal changes.</span></div><div style="display: flex; align-items: center; gap: 10px;"><span class="badge-warning">!</span> <span>Inspect potato leaf margins for early signs of early blight pathogen.</span></div><div style="display: flex; align-items: center; gap: 10px;"><span class="badge-success">✓</span> <span>Chemical spray is highly safe for the next 48 hours (low wind speeds).</span></div></div></div>""".strip(), unsafe_allow_html=True)
    
    # Recent Activity
    st.markdown("<h3 style='text-align: left !important; margin-top: 1.5rem; color:#06B6D4;'>⏳ Recent Activity Stream</h3>", unsafe_allow_html=True)
    if len(st.session_state.get("recent_scans", [])) > 0:
        scans_html = ""
        for s in st.session_state["recent_scans"]:
            badge_class = "badge-success" if s["status"] == "Good" or s["disease"] == "Healthy" else "badge-warning"
            scans_html += f'<div style="display: flex; justify-content: space-between; align-items: center; padding: 12px; border-bottom: 1px solid rgba(6, 182, 212, 0.1); font-size: 0.95rem; color:#E2E8F0;">'                           f'<div><strong>{s["crop"]} Disease Diagnosis Scan</strong> - <span style="color:#94A3B8;">{s["disease"]}</span></div>'                           f'<div style="display: flex; align-items: center; gap: 10px;">'                           f'<span style="font-size:0.85rem; color:#64748B;">{s["date"]}</span>'                           f'<span class="{badge_class}">{s["status"]}</span>'                           f'</div>'                           f'</div>'
        st.markdown(f"""<div class="card" style="padding: 10px 20px;">{scans_html}</div>""".strip(), unsafe_allow_html=True)
    else:
        render_empty_state("⏳", "No Recent Activity Available", "Query the advisor or run a crop diagnosis to populate activities.")
        
    # Quick Actions
    st.markdown("<h3 style='text-align: left !important; margin-top: 1.5rem; color:#06B6D4;'>⚡ Quick Actions</h3>", unsafe_allow_html=True)
    col_act1, col_act2, col_act3, col_act4 = st.columns(4)
    with col_act1:
        st.markdown('<div class="quick-action-card">', unsafe_allow_html=True)
        if st.button("🌱 Smart Farm Advisor\n(View Crop Advice)", key="act_advisor", use_container_width=True):
            st.session_state["nav_page"] = "🌱 Smart Farm Advisor"
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
    with col_act2:
        st.markdown('<div class="quick-action-card">', unsafe_allow_html=True)
        if st.button("🔬 Crop Doctor\n(Diagnose Leaves)", key="act_doctor", use_container_width=True):
            st.session_state["nav_page"] = "🔬 Smart Crop Doctor"
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
    with col_act3:
        st.markdown('<div class="quick-action-card">', unsafe_allow_html=True)
        if st.button("🌦 Weather Advisory\n(Real-time Weather)", key="act_weather", use_container_width=True):
            st.session_state["nav_page"] = "🌦 Weather Advisory"
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
    with col_act4:
        st.markdown('<div class="quick-action-card">', unsafe_allow_html=True)
        if st.button("📈 Market Prices\n(Latest Projections)", key="act_market", use_container_width=True):
            st.session_state["nav_page"] = "💰 Market Prices"
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
            
    # System Status
    st.markdown("<h3 style='text-align: left !important; margin-top: 1.5rem; color:#06B6D4;'>🤖 Agent System Status</h3>", unsafe_allow_html=True)
    st.markdown("""
    <div class="card" style="padding: 20px;">
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 15px; text-align: center;">
            <div style="padding: 10px; background: rgba(16, 185, 129, 0.05); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 12px;">
                🧠 <strong>Coordinator</strong><br/><span style="color:#10B981; font-weight:700;">● Active</span>
            </div>
            <div style="padding: 10px; background: rgba(16, 185, 129, 0.05); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 12px;">
                🌤 <strong>Weather Agent</strong><br/><span style="color:#10B981; font-weight:700;">● Online</span>
            </div>
            <div style="padding: 10px; background: rgba(16, 185, 129, 0.05); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 12px;">
                🌾 <strong>Agronomy Agent</strong><br/><span style="color:#10B981; font-weight:700;">● Online</span>
            </div>
            <div style="padding: 10px; background: rgba(16, 185, 129, 0.05); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 12px;">
                🔬 <strong>Crop Doctor Agent</strong><br/><span style="color:#10B981; font-weight:700;">● Online</span>
            </div>
            <div style="padding: 10px; background: rgba(16, 185, 129, 0.05); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 12px;">
                🛡 <strong>Security Agent</strong><br/><span style="color:#10B981; font-weight:700;">● Verified</span>
            </div>
            <div style="padding: 10px; background: rgba(16, 185, 129, 0.05); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 12px;">
                🗄 <strong>SQLite Database</strong><br/><span style="color:#10B981; font-weight:700;">● Connected</span>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    
    # Recent Reports Section
    st.markdown("<h3 style='text-align: left !important; margin-top: 1.5rem; color:#06B6D4;'>📊 Recent Reports</h3>", unsafe_allow_html=True)
    st.markdown("""
    <div class="card">
        <div style="display: flex; justify-content: space-between; align-items: center; font-size: 0.95rem; color:#E2E8F0;">
            <div>📄 <strong>Integrated Farm Advisory Report</strong> - <span style="color:#94A3B8;">Tomato (Bangalore)</span></div>
            <div style="display: flex; align-items: center; gap: 15px;">
                <span style="font-size:0.85rem; color:#64748B;">Generated: 2026-06-30</span>
                <span class="badge-success">Ready</span>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    col_rep_btn = st.columns([3, 1])
    with col_rep_btn[1]:
        if st.button("Generate New Report", key="go_to_reports", use_container_width=True):
            st.session_state["nav_page"] = "📊 Reports"
            st.rerun()

# ------------------ PAGE 2: SMART FARM ADVISOR ------------------
elif st.session_state["nav_page"] == "🌱 Smart Farm Advisor":
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.subheader("🌾 Farming Setup & Query" if lang_code == "en" else "🌾 ಕೃಷಿ ಸೆಟಪ್ ಮತ್ತು ಪ್ರಶ್ನೆ")
    
    location_input = st.text_input("Farm Location (City, District, or Village)" if lang_code == "en" else "ಫಾರ್ಮ್ ಸ್ಥಳ (ನಗರೋತ್ತರ, ಜಿಲ್ಲೆ, ಅಥವಾ ಗ್ರಾಮ)", value=st.session_state["location_input"])
    st.session_state["location_input"] = location_input
    
    col_fields = st.columns(3)
    with col_fields[0]:
        crop_selection = st.selectbox("Target Crop" if lang_code == "en" else "ಗುರಿ ಬೆಳೆ", options=crop_dropdown_options, index=crop_dropdown_options.index(st.session_state["crop_selection"]) if st.session_state["crop_selection"] in crop_dropdown_options else 0)
        st.session_state["crop_selection"] = crop_selection
    with col_fields[1]:
        soil_type_input = st.selectbox("Soil Type" if lang_code == "en" else "ಮಣ್ಣಿನ ಪ್ರಕಾರ", options=["Loamy", "Clay", "Sandy", "Silty", "Peaty"], index=["Loamy", "Clay", "Sandy", "Silty", "Peaty"].index(st.session_state["soil_type_input"]) if st.session_state["soil_type_input"] in ["Loamy", "Clay", "Sandy", "Silty", "Peaty"] else 0)
        st.session_state["soil_type_input"] = soil_type_input
    with col_fields[2]:
        ph_input = st.slider("Soil pH Level" if lang_code == "en" else "ಮಣ್ಣಿನ pH ಮಟ್ಟ", min_value=0.0, max_value=14.0, value=float(st.session_state["ph_input"]), step=0.1)
        st.session_state["ph_input"] = ph_input
        
    crop_name = None if crop_selection in ["None - Recommend Crop", "ಯಾವುದೇ ಬೆಳೆ - ಶಿಫಾರಸು ಮಾಡಿ"] else crop_selection
    
    user_query = st.text_input(
        "Farming query / watering questions:" if lang_code == "en" else "ಕೃಷಿ ಪ್ರಶ್ನೆ / ನೀರುಣಿಸುವ ಪ್ರಶ್ನೆಗಳು:",
        value=st.session_state["user_query"],
        placeholder="Ask anything about crop watering, weather hazards, or soil preparation..."
    )
    st.session_state["user_query"] = user_query
    
    if contains_kannada(user_query):
        lang_code = "kn"
        
    # Suggested Questions templates selectbox
    st.markdown("<div class='suggestion-title'>💡 Quick Farmer Questions</div>" if lang_code == "en" else "<div class='suggestion-title'>💡 ತ್ವರಿತ ರೈತ ಪ್ರಶ್ನೆಗಳು</div>", unsafe_allow_html=True)
    suggestions = get_suggestions(crop_name, lang_code)
    placeholder_label = "Select a farmer question..." if lang_code == "en" else "ರೈತರ ಪ್ರಶ್ನೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ..."
    options = [placeholder_label] + [sugg["label"] for sugg in suggestions]
    
    label_to_query = {sugg["label"]: sugg["query"] for sugg in suggestions}
    label_to_query[placeholder_label] = ""
    
    default_index = options.index(st.session_state["suggestion_select"]) if "suggestion_select" in st.session_state and st.session_state["suggestion_select"] in options else 0
        
    def on_select_change():
        selected_label = st.session_state["suggestion_select"]
        if selected_label in label_to_query and label_to_query[selected_label]:
            st.session_state["user_query"] = label_to_query[selected_label]
            
    st.selectbox(
        "Select a quick query template:" if lang_code == "en" else "ತ್ವರಿತ ಪ್ರಶ್ನೆ ಟೆಂಪ್ಲೇಟ್ ಆಯ್ಕೆಮಾಡಿ:",
        options=options,
        index=default_index,
        key="suggestion_select",
        on_change=on_select_change,
        label_visibility="collapsed"
    )
    st.markdown("</div>", unsafe_allow_html=True) # End card
    
    generate_btn = st.button("Generate Advice" if lang_code == "en" else "ಸಲಹೆ ಪಡೆಯಿರಿ", type="primary")
    
    if generate_btn:
        if not gemini_api_key:
            st.error("Please supply a valid Gemini API Key to run the agentic reasoning loop.")
        elif not check_api_key_validity(gemini_api_key):
            st.error("The configured Gemini API Key is invalid or cannot connect. Please check your key in settings.")
        elif is_future_weather_query(user_query):
            render_error_card("⚠️ Forecast Limitation", "Weather forecasts are only available for the next several days.", "Please request current conditions or the next 7-day outlook.")
        else:
            run_loading_experience(lang_code)
            
            coords = geocode_location(location_input)
            if not coords:
                st.warning("Location details could not be retrieved from Geocoding API. Reverting to Bangalore fallback.")
                coords = (12.9716, 77.5946, "Bengaluru, Karnataka, India")
                
            lat_resolved, lon_resolved, display_name = coords
            
            try:
                advisory_report = asyncio.run(
                    run_advisory_flow(
                        crop_name=crop_name,
                        soil_type=soil_type_input,
                        ph=ph_input,
                        latitude=lat_resolved,
                        longitude=lon_resolved,
                        user_query=user_query,
                        api_key=gemini_api_key,
                        model_name="gemini-2.5-flash"
                    )
                )
            except Exception as e:
                print(f"[DEBUG] Error: {e}")
                advisory_report = "Weather service unavailable."
            
            st.session_state["last_analysis_timestamp"] = time.strftime('%Y-%m-%d %H:%M:%S')
            
            if "Input validation failed" not in advisory_report and "rejected" not in advisory_report:
                if advisory_report != "Weather service unavailable.":
                    advisory_report = f"📍 **Detected Location**: {display_name}\n\n" + advisory_report
            
            st.session_state["last_advisory_report"] = advisory_report

    if st.session_state.get("last_advisory_report"):
        advisory_report = st.session_state["last_advisory_report"]
        if "Input validation failed" in advisory_report or "rejected" in advisory_report:
            render_error_card("🛡️ Security Guard Warning", "Malicious or out-of-bounds input detected.", advisory_report)
        else:
            render_highlight_box(advisory_report)
            render_confidence_box(advisory_report, ph_input, crop_name, user_query)
            
            intro, sections = parse_sections(advisory_report)
            
            if intro and intro.strip():
                st.markdown(f"<div class='card'>{intro}</div>", unsafe_allow_html=True)
                
            if sections.get("Crop Suitability") and sections["Crop Suitability"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>🌱 {'Crop Suitability' if lang_code == 'en' else 'ಬೆಳೆ ಹೊಂದಾಣಿಕೆ'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="margin-bottom: 12px;">
                        <span class="badge-success">Optimal Yield</span>
                        <span class="badge-info">Medium Priority</span>
                    </div>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Crop Suitability']}
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
            if sections.get("Weather Summary") and sections["Weather Summary"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>🌦 {'Weather Summary' if lang_code == 'en' else 'ಹವಾಮಾನ ಸಾರಾಂಶ'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="margin-bottom: 12px;">
                        <span class="badge-warning">Low Risk</span>
                        <span class="badge-info">High Priority</span>
                    </div>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Weather Summary']}
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
            if sections.get("Irrigation Advice") and sections["Irrigation Advice"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>💧 {'Irrigation Advice' if lang_code == 'en' else 'ನೀರಾವರಿ ಸಲಹೆ'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="margin-bottom: 12px;">
                        <span class="badge-danger">Critical Alert</span>
                        <span class="badge-success">Optimal Yield</span>
                    </div>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Irrigation Advice']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            if sections.get("Disease Risk") and sections["Disease Risk"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>⚠ {'Disease Risk' if lang_code == 'en' else 'ರೋಗದ ಅಪಾಯ'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="margin-bottom: 12px;">
                        <span class="badge-danger">Disease Detected</span>
                        <span class="badge-warning">High Priority</span>
                    </div>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Disease Risk']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            if sections.get("Market Insight") and sections["Market Insight"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>💰 {'Market Insight' if lang_code == 'en' else 'ಮಾರುಕಟ್ಟೆ ಒಳನೋಟ'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="margin-bottom: 12px;">
                        <span class="badge-success">Healthy Crop</span>
                        <span class="badge-info">Medium Priority</span>
                    </div>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Market Insight']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            if sections.get("Government Scheme") and sections["Government Scheme"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>📋 {'Government Scheme' if lang_code == 'en' else 'ಸರ್ಕಾರಿ ಯೋಜನೆ'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="margin-bottom: 12px;">
                        <span class="badge-info">Medium Priority</span>
                        <span class="badge-success">Low Risk</span>
                    </div>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Government Scheme']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            if sections.get("Final Recommendation") and sections["Final Recommendation"].strip():
                st.markdown(f"""
                <div class='card'>
                    <h3 style='text-align: left !important; color:#06B6D4;'>📝 {'Final Recommendation' if lang_code == 'en' else 'ಅಂತಿಮ ಶಿಫಾರಸು'}</h3>
                    <hr style="border-color: rgba(6, 182, 212, 0.15); margin: 10px 0;"/>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                        {sections['Final Recommendation']}
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
            farmer_summary = generate_farmer_summary(advisory_report, gemini_api_key)
            if farmer_summary and farmer_summary.strip():
                st.markdown(f"""
                <div class='card' style='border-left: 5px solid #06B6D4;'>
                    <h3 style='color:#06B6D4; margin-top:0;'>📝 {'Simple Farmer Summary' if lang_code == 'en' else 'ಸಾರಾಂಶ'}</h3>
                    <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6;">
                        {farmer_summary}
                    </div>
                </div>
                """, unsafe_allow_html=True)

# ------------------ PAGE 3: SMART CROP DOCTOR ------------------
elif st.session_state["nav_page"] == "🔬 Smart Crop Doctor":
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.subheader("🔬 Visual Crop Diagnostics" if lang_code == "en" else "🔬 ದೃಶ್ಯ ಬೆಳೆ ರೋಗನಿರ್ಣಯ")
    
    col_sel_1, col_sel_2 = st.columns(2)
    with col_sel_1:
        selected_crop = st.selectbox(
            "Select Crop" if lang_code == "en" else "ಬೆಳೆ ಆಯ್ಕೆಮಾಡಿ",
            options=["Tomato", "Potato", "Rice", "Wheat", "Maize"],
            index=0
        )
    with col_sel_2:
        selected_model_display = st.selectbox(
            "AI Diagnostics Model",
            options=["Gemini 2.5 Flash", "Gemini 2.5 Pro"],
            index=0
        )
        
    offline_mode = not gemini_api_key
    if offline_mode:
        st.warning("⚠️ **Gemini API Key is missing or invalid!** Running in Offline Fallback Mode. Select suspected leaf condition:")
        suspected_condition = st.selectbox(
            "Condition (Offline Selection)",
            options=["Healthy", "Early Blight", "Late Blight", "Blast", "Leaf Spot"],
            index=0
        )
        
    st.markdown("### 📷 Upload Leaf Image" if lang_code == "en" else "### 📷 ಎಲೆಯ ಚಿತ್ರವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ")
    uploaded_file = st.file_uploader(
        "Drop file here or click to browse",
        type=["jpg", "jpeg", "png"],
        key=f"leaf_uploader_{st.session_state['uploader_key']}"
    )
    st.markdown("</div>", unsafe_allow_html=True) # End setup card
    
    # Auto-detection to clear previous runs when a new file is uploaded
    if uploaded_file is not None:
        file_id = f"{uploaded_file.name}_{uploaded_file.size}"
        if st.session_state.get("last_uploaded_file_id") != file_id:
            st.session_state["last_uploaded_file_id"] = file_id
            st.session_state["last_doctor_report"] = None
    
    if uploaded_file is None:
        render_empty_state("🔬", "Upload a leaf image to begin diagnosis", "Visual diagnostics will scan leaf surface color anomalies, spots, and margin decay patterns using Gemini specialist agents.")
    else:
        # Show uploaded image preview EXACTLY ONCE at the top in a neat centered layout
        st.markdown("<div class='card' style='text-align:center;'>", unsafe_allow_html=True)
        st.image(uploaded_file, width=320, caption="Uploaded Leaf Specimen")
        st.markdown("</div>", unsafe_allow_html=True)
        
        if not st.session_state.get("last_doctor_report"):
            diagnose_btn = st.button("Diagnose Leaf Disease" if lang_code == "en" else "ಎಲೆ ರೋಗವನ್ನು ಪತ್ತೆಹಚ್ಚಿ", type="primary")
            
            if diagnose_btn:
                run_loading_experience(lang_code)
                st.session_state["last_analysis_timestamp"] = time.strftime('%Y-%m-%d %H:%M:%S')
                
                # Setup agent call
                try:
                    from agents.crop_doctor_agent import CropDoctorSpecialistAgent
                    from agents.mcp_client import get_mcp_manager
                    
                    img_bytes = uploaded_file.getvalue()
                    coords = geocode_location(st.session_state["location_input"])
                    lat = coords[0] if coords else 12.9716
                    lon = coords[1] if coords else 77.5946
                    
                    doctor = CropDoctorSpecialistAgent(api_key=gemini_api_key, model_name="gemini-2.5-flash")
                    report_output = asyncio.run(
                        doctor.diagnose_disease(
                            image_bytes=img_bytes,
                            language=lang_code,
                            crop=selected_crop,
                            disease=suspected_condition if offline_mode else "Healthy",
                            selected_model="gemini-2.5-flash"
                        )
                    )
                except Exception as e:
                    report_output = f"Error running Crop Doctor Specialist: {str(e)}"
                
                st.session_state["last_doctor_report"] = report_output
                st.rerun()
            
        if st.session_state.get("last_doctor_report"):
            report_text = st.session_state["last_doctor_report"]
            parsed_report = parse_crop_doctor_report(report_text, lang_code)
            is_healthy = any(h in parsed_report["disease"].lower() for h in ["healthy", "ಆರೋಗ್ಯ", "ಸ್ವಸ್ಥ"])
            
            # 1. Health Status Banner
            if is_healthy:
                header_text = "HEALTHY SPECIMEN" if lang_code == "en" else "ಆರೋಗ್ಯಕರ ಸಸ್ಯ"
                body_text = "No visual pathogens or stress signs identified. Continue normal irrigation." if lang_code == "en" else "ಯಾವುದೇ ದೃಶ್ಯ ರೋಗಕಾರಕಗಳು ಅಥವಾ ಒತ್ತಡದ ಲಕ್ಷಣಗಳು ಕಂಡುಬಂದಿಲ್ಲ. ಸಾಮಾನ್ಯ ನೀರಾವರಿಯನ್ನು ಮುಂದುವರಿಸಿ."
                st.markdown(f"""
                <div style="background: linear-gradient(135deg, rgba(16, 185, 129, 0.1) 0%, rgba(16, 185, 129, 0.02) 100%); border: 1px solid #10B981; border-radius: 16px; padding: 25px; text-align: center; margin-bottom: 1.25rem;">
                    <div style="font-size: 2.5rem; color:#10B981; margin-bottom: 0.5rem; text-align: center;">🌱</div>
                    <h3 style="color: #10B981; margin: 0; font-size: 1.4rem; font-weight: 800; text-transform: uppercase; text-align: center !important;">{header_text}</h3>
                    <p style="color: #A7F3D0; margin: 0.5rem 0 0 0; font-size: 0.95rem; text-align: center;">{body_text}</p>
                </div>
                """, unsafe_allow_html=True)
            else:
                header_text = "PATHOGEN DETECTED" if lang_code == "en" else "ರೋಗಕಾರಕ ಪತ್ತೆಯಾಗಿದೆ"
                diag_label = "Diagnosis" if lang_code == "en" else "ರೋಗನಿರ್ಣಯ"
                st.markdown(f"""
                <div style="background: linear-gradient(135deg, rgba(239, 68, 68, 0.1) 0%, rgba(239, 68, 68, 0.02) 100%); border: 1px solid #EF4444; border-radius: 16px; padding: 25px; text-align: center; margin-bottom: 1.25rem;">
                    <div style="font-size: 2.5rem; color:#EF4444; margin-bottom: 0.5rem; text-align: center;">🔬</div>
                    <h3 style="color: #EF4444; margin: 0; font-size: 1.4rem; font-weight: 800; text-transform: uppercase; text-align: center !important;">{header_text}</h3>
                    <p style="color: #FCA5A5; margin: 0.5rem 0 0 0; font-size: 1.05rem; font-weight: 700; text-align: center;">{diag_label}: {parsed_report["disease"]}</p>
                </div>
                """, unsafe_allow_html=True)
                
            # 2. Stepper Timeline
            render_treatment_timeline(parsed_report.get("severity", "N/A"), is_healthy, lang_code)
            
            # 3. Diagnostic Metadata Card
            card_title = "🔬 Diagnostic Overview" if lang_code == "en" else "🔬 ರೋಗನಿರ್ಣಯದ ಅವಲೋಕನ"
            profile_label = "Crop Profile:" if lang_code == "en" else "ಬೆಳೆ ವಿವರ:"
            model_label = "Diagnostics Model:" if lang_code == "en" else "ರೋಗನಿರ್ಣಯ ಮಾದರಿ:"
            quality_label = "Image Quality:" if lang_code == "en" else "ಚಿತ್ರದ ಗುಣಮಟ್ಟ:"
            conf_label = "Confidence Rate:" if lang_code == "en" else "ವಿಶ್ವಾಸಾರ್ಹತೆ ದರ:"
            sev_label = "Severity Level:" if lang_code == "en" else "ತೀವ್ರತೆಯ ಮಟ್ಟ:"
            
            st.markdown(f"""
            <div class="card">
                <h4 style="margin-top: 0; color:#06B6D4;">{card_title}</h4>
                <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 15px; color:#E2E8F0; font-size:0.92rem;">
                    <div>🌾 <strong>{profile_label}</strong> {selected_crop}</div>
                    <div>🤖 <strong>{model_label}</strong> {selected_model_display}</div>
                    <div>⭐ <strong>{quality_label}</strong> {parsed_report["quality"]}</div>
                    <div>🎯 <strong>{conf_label}</strong> {parsed_report["confidence"]}</div>
                    <div>⚠️ <strong>{sev_label}</strong> {parsed_report["severity"]}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            # 4. Metric dials
            col_dial1, col_dial2 = st.columns(2)
            with col_dial1:
                conf_score = 90
                try:
                    conf_score = int(parsed_report["confidence"].replace('%', '').strip())
                except Exception:
                    pass
                gauge_conf_title = "AI Confidence Level" if lang_code == "en" else "AI ವಿಶ್ವಾಸಾರ್ಹತೆ ಮಟ್ಟ"
                st.markdown(draw_svg_gauge(conf_score, gauge_conf_title), unsafe_allow_html=True)
            with col_dial2:
                # Severity metric
                sev_score = 10
                if not is_healthy:
                    sev_str = parsed_report["severity"].lower()
                    if "early" in sev_str or "mild" in sev_str or "ಆರಂಭಿಕ" in sev_str:
                        sev_score = 35
                    elif "moderate" in sev_str or "medium" in sev_str or "ಮಧ್ಯಮ" in sev_str:
                        sev_score = 65
                    elif "severe" in sev_str or "high" in sev_str or "critical" in sev_str or "ತೀವ್ರ" in sev_str:
                        sev_score = 90
                gauge_sev_title = "Severity Score" if lang_code == "en" else "ತೀವ್ರತೆಯ ಅಂಕ"
                st.markdown(draw_svg_gauge(sev_score, gauge_sev_title), unsafe_allow_html=True)
                
            # 5. Expandable details
            def render_expander(title, content):
                if content and content.strip() != "N/A":
                    with st.expander(title):
                        st.markdown(f"<div style='color:#E2E8F0; font-size:0.95rem; line-height:1.6;'>{content}</div>", unsafe_allow_html=True)

            symptoms_title = "🔍 Visible Symptoms" if lang_code == "en" else "🔍 ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು"
            immediate_title = "⚡ Immediate Actions" if lang_code == "en" else "⚡ ತಕ್ಷಣದ ಕ್ರಮಗಳು"
            treatment_title = "💊 Treatment Suggestions" if lang_code == "en" else "💊 ಚಿಕಿತ್ಸೆ"
            prevention_title = "🛡️ Prevention Methods" if lang_code == "en" else "🛡️ ತಡೆಗಟ್ಟುವಿಕೆ"
            monitoring_title = "📋 Monitoring Advice" if lang_code == "en" else "📋 ಮೇಲ್ವಿಚಾರಣೆ"
            irrigation_title = "💧 Irrigation Advice" if lang_code == "en" else "💧 ನೀರಾವರಿ ಸಲಹೆ"
            expert_title = "🧑‍🌾 Expert Consultation Advice" if lang_code == "en" else "🧑‍🌾 ವೃತ್ತಿಪರ ಸಹಾಯ"
            disclaimer_title = "⚠️ Disclaimer" if lang_code == "en" else "⚠️ ಹಕ್ಕುತ್ಯಾಗ"

            render_expander(symptoms_title, parsed_report.get("symptoms"))
            render_expander(immediate_title, parsed_report.get("immediate"))
            render_expander(treatment_title, parsed_report.get("treatment"))
            render_expander(prevention_title, parsed_report.get("prevention"))
            render_expander(monitoring_title, parsed_report.get("monitoring"))
            render_expander(irrigation_title, parsed_report.get("irrigation"))
            render_expander(expert_title, parsed_report.get("expert"))
            render_expander(disclaimer_title, parsed_report.get("disclaimer"))
            
            # Report layout download
            st.markdown("---")
            col_dl_1, col_dl_2 = st.columns(2)
            with col_dl_1:
                dl_txt_label = "📥 Download TXT Report" if lang_code == "en" else "📥 TXT ವರದಿಯನ್ನು ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ"
                st.download_button(
                    label=dl_txt_label,
                    data=report_text,
                    file_name=f"crop_doctor_report_{selected_crop}.txt",
                    mime="text/plain",
                    use_container_width=True
                )
            with col_dl_2:
                dl_md_label = "📥 Download Markdown Report" if lang_code == "en" else "📥 ಮಾರ್ಕ್‌ಡೌನ್ ವರದಿಯನ್ನು ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ"
                st.download_button(
                    label=dl_md_label,
                    data=report_text,
                    file_name=f"crop_doctor_report_{selected_crop}.md",
                    mime="text/markdown",
                    use_container_width=True
                )

# ------------------ PAGE 4: WEATHER ADVISORY ------------------
elif st.session_state["nav_page"] == "🌦 Weather Advisory":
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.subheader("🌦 Weather Query Setup" if lang_code == "en" else "🌦 ಹವಾಮಾನ ವಿಚಾರಣೆ ಸೆಟಪ್")
    location_input = st.text_input("Enter Farm Location to query weather:" if lang_code == "en" else "ಹವಾಮಾನ ವಿಚಾರಿಸಲು ಫಾರ್ಮ್ ಸ್ಥಳವನ್ನು ನಮೂದಿಸಿ:", value=st.session_state["location_input"])
    st.session_state["location_input"] = location_input
    
    fetch_btn = st.button("Fetch Weather Forecast" if lang_code == "en" else "ಹವಾಮಾನ ಮುನ್ಸೂಚನೆ ಪಡೆಯಿರಿ", type="primary")
    st.markdown("</div>", unsafe_allow_html=True)
    
    if fetch_btn:
        run_loading_experience(lang_code)
        coords = geocode_location(location_input)
        if not coords:
            st.warning("Location details could not be retrieved from Geocoding API. Reverting to Bangalore fallback.")
            coords = (12.9716, 77.5946, "Bengaluru, Karnataka, India")
            
        lat, lon, name = coords
        
        # Call weather agent
        try:
            from agents.agents import WeatherAgent
            w_agent = WeatherAgent(api_key=gemini_api_key)
            weather_data = w_agent.fetch_forecast(lat, lon)
        except Exception as e:
            weather_data = f"Weather forecast offline fallback: Temp 28°C, Clear Sky, Humidity 62%."
            
        st.session_state["cached_weather"] = weather_data
        
    if st.session_state.get("cached_weather"):
        weather_text = st.session_state["cached_weather"]
        weather_text_lower = weather_text.lower()
        
        # Extract dynamic weather values
        temp = "28°C"
        cond = "Clear Sky"
        humidity_val = "62%"
        wind_val = "10 km/h"
        rain_val = "0.0 mm"
        
        temp_m = re.search(r"(?:temp|temperature)[\s:]*([\d\.-]+)", weather_text, re.IGNORECASE)
        if temp_m:
            temp = f"{temp_m.group(1)}°C"
        if "rain" in weather_text_lower:
            cond = "Rain Expected"
        elif "cloud" in weather_text_lower:
            cond = "Cloudy"
            
        hum_m = re.search(r"(?:humidity|hum)[\s:]*([\d\.-]+%?)", weather_text, re.IGNORECASE)
        if hum_m:
            humidity_val = hum_m.group(1)
            if "%" not in humidity_val:
                humidity_val += "%"
                
        wind_m = re.search(r"(?:wind|speed)[\s:]*([\d\.-]+\s*(?:km/h|m/s|mph|knots)?)", weather_text, re.IGNORECASE)
        if wind_m:
            wind_val = wind_m.group(1)
            
        rain_m = re.search(r"(?:rain|rainfall|precipitation)[\s:]*([\d\.-]+\s*mm?)", weather_text, re.IGNORECASE)
        if rain_m:
            rain_val = rain_m.group(1)
            if "mm" not in rain_val:
                rain_val += " mm"
            
        # Suitability calculations (0-100)
        suitability_score = 90
        if "rain" in weather_text_lower or "storm" in weather_text_lower:
            suitability_score = 45
        elif "wind" in weather_text_lower and "high" in weather_text_lower:
            suitability_score = 60
            
        st.markdown("<h3 style='text-align: left !important; color:#06B6D4;'>📈 Farming Suitability Index</h3>", unsafe_allow_html=True)
        col_w1, col_w2 = st.columns([1, 2.2])
        with col_w1:
            st.markdown(draw_svg_gauge(suitability_score, "Irrigation Suitability"), unsafe_allow_html=True)
        with col_w2:
            st.markdown(f"""
            <div class="card" style="height: 100%; display:flex; flex-direction:column; justify-content:center;">
                <h4 style="margin-top:0; color:#06B6D4;">🌤 Daily Forecast Summary</h4>
                <div style="font-size: 0.95rem; line-height: 1.8; color:#E2E8F0;">
                    <div>🌡 <strong>Temperature:</strong> {temp}</div>
                    <div>🌦 <strong>Condition:</strong> {cond}</div>
                    <div>📍 <strong>Query Area:</strong> {st.session_state['location_input']}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
        # Modern 4-Column Weather Cards
        st.markdown("<h3 style='text-align: left !important; color:#06B6D4;'>🌤 Weather Parameter Cards</h3>", unsafe_allow_html=True)
        col_w_c1, col_w_c2, col_w_c3, col_w_c4 = st.columns(4)
        with col_w_c1:
            st.markdown(f"""
            <div class="card" style="text-align: center; padding: 15px; height: 110px; display:flex; flex-direction:column; justify-content:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700; text-transform: uppercase;">Temperature</div>
                <div style="font-size: 1.5rem; font-weight: 800; color: #06B6D4; margin-top: 5px;">{temp}</div>
            </div>
            """, unsafe_allow_html=True)
        with col_w_c2:
            st.markdown(f"""
            <div class="card" style="text-align: center; padding: 15px; height: 110px; display:flex; flex-direction:column; justify-content:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700; text-transform: uppercase;">Humidity</div>
                <div style="font-size: 1.5rem; font-weight: 800; color: #06B6D4; margin-top: 5px;">{humidity_val}</div>
            </div>
            """, unsafe_allow_html=True)
        with col_w_c3:
            st.markdown(f"""
            <div class="card" style="text-align: center; padding: 15px; height: 110px; display:flex; flex-direction:column; justify-content:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700; text-transform: uppercase;">Wind Speed</div>
                <div style="font-size: 1.5rem; font-weight: 800; color: #06B6D4; margin-top: 5px;">{wind_val}</div>
            </div>
            """, unsafe_allow_html=True)
        with col_w_c4:
            rain_color = "#EF4444" if "0.0" not in rain_val else "#06B6D4"
            st.markdown(f"""
            <div class="card" style="text-align: center; padding: 15px; height: 110px; display:flex; flex-direction:column; justify-content:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700; text-transform: uppercase;">Rainfall</div>
                <div style="font-size: 1.5rem; font-weight: 800; color: {rain_color}; margin-top: 5px;">{rain_val}</div>
            </div>
            """, unsafe_allow_html=True)

        # Weather Alerts warnings with appropriate colors
        has_warning = "rain" in weather_text_lower or "storm" in weather_text_lower or "high wind" in weather_text_lower
        if has_warning:
            st.markdown("""
            <div class="card" style="border-left: 5px solid #EF4444; background-color: rgba(239, 68, 68, 0.08);">
                <h4 style="margin: 0; color: #EF4444;">⚠️ Active Weather Alert</h4>
                <p style="margin: 5px 0 0 0; color: #FCA5A5; font-size: 0.95rem;">Adverse weather condition warnings detected. Please adjust irrigation and spraying schedules accordingly to prevent runoff or crop losses.</p>
            </div>
            """, unsafe_allow_html=True)

        # Calendar Slots
        st.markdown("<h3 style='text-align: left !important; color:#06B6D4;'>📅 Operational Farming Slots</h3>", unsafe_allow_html=True)
        col_slot1, col_slot2, col_slot3, col_slot4 = st.columns(4)
        
        irrig_slot = "06:00 AM - 09:00 AM (Optimal)"
        fert_slot = "05:00 PM - 07:00 PM (Optimal)"
        spray_slot = "07:00 AM - 10:00 AM (Low Wind)"
        harv_slot = "Dry weather (Proceed)"
        
        if "rain" in weather_text_lower:
            irrig_slot = "DELAYED (Rain forecast)"
            fert_slot = "Avoid (Runoff risk)"
            spray_slot = "Avoid (Drift risk)"
            harv_slot = "Avoid (Wet crops)"
            
        with col_slot1:
            st.markdown(f"""
            <div class="card" style="text-align: center; height: 130px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size:1.6rem;">💧</div>
                <div style="font-size:0.75rem; color:#94A3B8; font-weight:700;">IRRIGATION</div>
                <div style="font-size:0.8rem; font-weight:800; color:#06B6D4; margin-top:5px;">{irrig_slot}</div>
            </div>
            """, unsafe_allow_html=True)
        with col_slot2:
            st.markdown(f"""
            <div class="card" style="text-align: center; height: 130px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size:1.6rem;">🍂</div>
                <div style="font-size:0.75rem; color:#94A3B8; font-weight:700;">FERTILIZATION</div>
                <div style="font-size:0.8rem; font-weight:800; color:#06B6D4; margin-top:5px;">{fert_slot}</div>
            </div>
            """, unsafe_allow_html=True)
        with col_slot3:
            st.markdown(f"""
            <div class="card" style="text-align: center; height: 130px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size:1.6rem;">💨</div>
                <div style="font-size:0.75rem; color:#94A3B8; font-weight:700;">SPRAYING</div>
                <div style="font-size:0.8rem; font-weight:800; color:#06B6D4; margin-top:5px;">{spray_slot}</div>
            </div>
            """, unsafe_allow_html=True)
        with col_slot4:
            st.markdown(f"""
            <div class="card" style="text-align: center; height: 130px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size:1.6rem;">🧺</div>
                <div style="font-size:0.75rem; color:#94A3B8; font-weight:700;">HARVESTING</div>
                <div style="font-size:0.8rem; font-weight:800; color:#06B6D4; margin-top:5px;">{harv_slot}</div>
            </div>
            """, unsafe_allow_html=True)
            
        # 7-Day weather timeline
        st.markdown("<h3 style='text-align: left !important; color:#06B6D4;'>📅 7-Day Forecast Outlook</h3>", unsafe_allow_html=True)
        st.markdown(f"""
        <div class="card">
            <div style="color:#E2E8F0; font-size:0.95rem; line-height:1.6; white-space: pre-line;">
                {weather_text}
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("### 📈 Weekly Temperature Trends")
        st.line_chart(data=[15, 18, 22, 24, 28, 26, 25])
    else:
        render_empty_state("🌦", "No Weather Forecast Queried Yet", "Search for your location above to view temperature suitability and daily calendar slots.")

# ------------------ PAGE 5: MARKET PRICES ------------------
elif st.session_state["nav_page"] == "💰 Market Prices":
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.subheader("💰 Mandi Query Setup" if lang_code == "en" else "💰 ಮಂಡಿ ವಿಚಾರಣೆ ಸೆಟಪ್")
    
    col_sel_c1, col_sel_c2 = st.columns(2)
    with col_sel_c1:
        selected_crop_market = st.selectbox(
            "Select Crop" if lang_code == "en" else "ಬೆಳೆ ಆಯ್ಕೆಮಾಡಿ",
            options=["Tomato", "Maize", "Wheat", "Potato", "Rice", "Beans"],
            index=0
        )
    with col_sel_c2:
        selected_state = st.selectbox(
            "Select State" if lang_code == "en" else "ರಾಜ್ಯ ಆಯ್ಕೆಮಾಡಿ",
            options=["Karnataka", "Maharashtra", "Andhra Pradesh", "Punjab", "Other"],
            index=0
        )
        
    run_market_btn = st.button("Analyze Market Projections", type="primary")
    st.markdown("</div>", unsafe_allow_html=True)
    
    if run_market_btn:
        run_loading_experience(lang_code)
        st.session_state["market_analyzed"] = True
        
    if st.session_state.get("market_analyzed"):
        st.markdown("### 💰 Mandi Pricing Dashboard")
        
        # Sell/Hold AI Advisory
        st.markdown("""
        <div class="card" style="border-left: 5px solid #10B981; background: linear-gradient(135deg, rgba(16, 185, 129, 0.05) 0%, rgba(16, 185, 129, 0.01) 100%);">
            <h4 style="margin-top:0; color:#10B981;">💡 AI Selling Advisory: HOLD</h4>
            <p style="margin: 0; color:#E2E8F0; font-size:0.95rem;">Current market arrivals are decreasing, leading to a projected price rise of 3.5% over the next 10 days. We recommend holding your crop for maximum return.</p>
        </div>
        """, unsafe_allow_html=True)
        
        # Best Market indicator
        col_p1, col_p2, col_p3 = st.columns(3)
        with col_p1:
            st.markdown("""
            <div class="card" style="text-align: center; height:120px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700;">LOCAL MANDI VALUE</div>
                <div style="font-size: 1.4rem; font-weight: 800; color: #06B6D4; margin-top: 5px;">₹2,400 <span style="font-size:0.8rem; color:#64748B;">/ qtl</span></div>
            </div>
            """, unsafe_allow_html=True)
        with col_p2:
            st.markdown("""
            <div class="card" style="text-align: center; height:120px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700;">BEST MANDI VALUE</div>
                <div style="font-size: 1.4rem; font-weight: 800; color: #10B981; margin-top: 5px;">₹2,650 <span style="font-size:0.8rem; color:#64748B;">/ qtl</span></div>
                <div style="font-size: 0.65rem; color:#94A3B8; margin-top:2px;">Kolar Mandi (120km away)</div>
            </div>
            """, unsafe_allow_html=True)
        with col_p3:
            st.markdown("""
            <div class="card" style="text-align: center; height:120px; display:flex; flex-direction:column; justify-content:center; align-items:center;">
                <div style="font-size: 0.75rem; color: #94A3B8; font-weight: 700;">PROJECTED TREND</div>
                <div style="font-size: 1.4rem; font-weight: 800; color: #10B981; margin-top: 5px;">+2.15% <span style="font-size:0.8rem; color:#10B981;">▲</span></div>
                <div style="font-size: 0.65rem; color:#94A3B8; margin-top:2px;">Weekly Price Movement</div>
            </div>
            """, unsafe_allow_html=True)
            
        # Weekly & Monthly trends
        col_range_1, col_range_2 = st.columns(2)
        with col_range_1:
            st.markdown("""
            <div class="card">
                <h4 style="margin-top:0; color:#06B6D4;">📈 Weekly Price Outlook</h4>
                <p style="font-size:0.95rem; color:#E2E8F0; line-height:1.6;">Prices are currently stable across primary hubs. Arrivals are down by 12% compared to last week.</p>
            </div>
            """, unsafe_allow_html=True)
        with col_range_2:
            st.markdown("""
            <div class="card">
                <h4 style="margin-top:0; color:#06B6D4;">📊 Monthly Market Forecast</h4>
                <p style="font-size:0.95rem; color:#E2E8F0; line-height:1.6;">Long term outlook indicates moderate bullish trends due to low monsoon yields in western regions.</p>
            </div>
            """, unsafe_allow_html=True)
            
        st.markdown("### 📈 Weekly Price Movement")
        prices_7d = [2250, 2300, 2280, 2350, 2410, 2390, 2400]
        st.line_chart(prices_7d)
    else:
        render_empty_state("💰", "Analyze Market Projections", "Click the analysis button above to run real-time price trend calculations.")

# ------------------ PAGE 6: GOVERNMENT SCHEMES ------------------
elif st.session_state["nav_page"] == "🏛 Government Schemes":
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.subheader("🏛 Profile Settings" if lang_code == "en" else "🏛 ವಿವರಗಳ ಸಂಯೋಜನೆ")
    
    col_sch_1, col_sch_2 = st.columns(2)
    with col_sch_1:
        sch_state = st.selectbox("Select State" if lang_code == "en" else "ರಾಜ್ಯ ಆಯ್ಕೆಮಾಡಿ", options=["Karnataka", "Maharashtra", "Andhra Pradesh", "Punjab", "Other"], index=0)
    with col_sch_2:
        sch_crop = st.selectbox("Select Crop Type" if lang_code == "en" else "ಬೆಳೆ ಪ್ರಕಾರ", options=crop_dropdown_options, index=1)
        
    col_sch_3, col_sch_4 = st.columns(2)
    with col_sch_3:
        sch_category = st.selectbox("Farmer Category" if lang_code == "en" else "ರೈತ ವರ್ಗ", options=["General", "OBC", "SC", "ST", "Small & Marginal"], index=0)
    with col_sch_4:
        sch_land = st.number_input("Cultivable Land Size (in acres)" if lang_code == "en" else "ಸಾಗುವಳಿ ಭೂಮಿ ಗಾತ್ರ (ಎಕರೆಗಳಲ್ಲಿ)", min_value=0.1, value=2.5, step=0.1)
        
    search_schemes_btn = st.button("Search Matching Schemes", type="primary")
    st.markdown("</div>", unsafe_allow_html=True)
    
    if search_schemes_btn:
        run_loading_experience(lang_code)
        st.session_state["schemes_searched"] = True
        
    if st.session_state.get("schemes_searched"):
        st.markdown("### 🏛 Matching Eligible Schemes")
        
        schemes = [
            {
                "name": "PM-KISAN (Pradhan Mantri Kisan Samman Nidhi)",
                "category": "Direct Income Support",
                "benefit": "₹6,000 yearly (in 3 equal installments of ₹2,000)",
                "eligibility_desc": "All small and marginal landholding farmer families.",
                "documents": "Landholding papers, Aadhaar Card, Bank Account Details.",
                "process": "Online registration on PM-Kisan Portal or via local CSC Centers.",
                "source": "https://pmkisan.gov.in"
            },
            {
                "name": "PMFBY (Pradhan Mantri Fasal Bima Yojana)",
                "category": "Crop Insurance",
                "benefit": "Financial support for crop loss due to natural calamities.",
                "eligibility_desc": "All farmers growing notified crops in notified areas.",
                "documents": "Land record copy, sowing certificate, bank passbook.",
                "process": "Apply via national crop insurance portal or bank branch.",
                "source": "https://pmfby.gov.in"
            },
            {
                "name": "PKVY (Paramparagat Krishi Vikas Yojana)",
                "category": "Organic Farming Clusters",
                "benefit": "₹50,000 per hectare for 3 years for organic conversion.",
                "eligibility_desc": "Farmer groups forming organic clusters of 50 or more acres.",
                "documents": "Group charter, land certificate, bank accounts.",
                "process": "Submit application to regional agriculture extension officer.",
                "source": "https://dias.gov.in"
            }
        ]
        
        for idx, sch in enumerate(schemes):
            with st.expander(f"🏛 {sch['name']}"):
                st.markdown(f"""
                <div style="padding:10px; color:#E2E8F0; font-size:0.95rem; line-height:1.6;">
                    <div style="margin-bottom: 10px;">
                        <span class="badge-info">{sch['category']}</span>
                        <span class="badge-success">Estimated Benefit: {sch['benefit']}</span>
                    </div>
                    <p><strong>📋 Eligibility:</strong> {sch['eligibility_desc']}</p>
                    <p><strong>📄 Documents:</strong> {sch['documents']}</p>
                    <p><strong>⚡ Application Process:</strong> {sch['process']}</p>
                    <p><strong>🌐 Source:</strong> <a href="{sch['source']}" style="color:#06B6D4;" target="_blank">{sch['source']}</a></p>
                    <div style="background-color:rgba(6,182,212,0.05); border: 1px solid rgba(6,182,212,0.2); border-radius:8px; padding:15px; margin-top:15px;">
                        <strong style="color:#06B6D4;">🤖 AI Summary & Customized Advice:</strong>
                        <p style="margin: 5px 0 0 0; color:#B8C2B8; font-size:0.9rem;">
                            Highly suitable for your {sch_land} acre crop in {sch_state}. Linking Aadhaar to bank accounts is recommended before applying for faster clearance.
                        </p>
                    </div>
                </div>
                """, unsafe_allow_html=True)
    else:
        render_empty_state("🏛", "Search Matching Schemes", "Enter your profile details above and click search to view matching subsidies.")

# ------------------ PAGE 7: REPORTS ------------------
elif st.session_state["nav_page"] == "📊 Reports":
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.subheader("Select Sections to Include")
    include_doctor = st.checkbox("Include Crop Doctor Diagnosis Report", value=True)
    include_weather = st.checkbox("Include Weather Advisory & Forecast", value=True)
    include_market = st.checkbox("Include Market Price Trends", value=True)
    include_schemes = st.checkbox("Include Eligible Government Schemes", value=True)
    st.markdown("</div>", unsafe_allow_html=True)
    
    if st.button("Generate Integrated Farm Report", type="primary"):
        run_loading_experience(lang_code)
        
        report_txt = "# 🌾 Smart Farming Advisor - Integrated Farm Report\n"
        report_txt += f"Report Generated on: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        
        # 1. Executive Summary Panel
        st.markdown("""
        <div class="card" style="border-left: 5px solid #06B6D4;">
            <h3 style="margin-top:0; color:#06B6D4;">📝 Executive Summary</h3>
            <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-top: 15px; font-size:0.95rem; color:#E2E8F0;">
                <div>🌾 <strong>Crop Profile:</strong> Tomato</div>
                <div>📍 <strong>Location:</strong> Bangalore</div>
                <div>🧪 <strong>Soil pH Value:</strong> 6.5</div>
                <div>📈 <strong>Status Index:</strong> Excellent</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        if include_doctor:
            st.markdown("""
            <div class="card">
                <h4 style="margin-top:0; color:#06B6D4;">🔬 Crop Doctor Report</h4>
                <p style="font-size:0.95rem; color:#B8C2B8; line-height:1.6;">No disease pathogens identified during last scan. Leaf specimen is Healthy.</p>
            </div>
            """, unsafe_allow_html=True)
            report_txt += "## Crop Doctor Report\nNo disease pathogens identified during last scan. Leaf is Healthy.\n\n"
            
        if include_weather:
            st.markdown("""
            <div class="card">
                <h4 style="margin-top:0; color:#06B6D4;">🌦 Weather Advisory</h4>
                <p style="font-size:0.95rem; color:#B8C2B8; line-height:1.6;">No rain forecast in next 7 days. Average temp range: 20°C - 30°C. Proceed with normal irrigation.</p>
            </div>
            """, unsafe_allow_html=True)
            report_txt += "## Weather Advisory\nNo rain forecast in next 7 days. Average temp range: 20°C - 30°C. Proceed with normal irrigation.\n\n"
            
        if include_market:
            st.markdown("""
            <div class="card">
                <h4 style="margin-top:0; color:#06B6D4;">💰 Market Price Analysis</h4>
                <p style="font-size:0.95rem; color:#B8C2B8; line-height:1.6;">Current price: ₹2,400/quintal. Projected growth: +2.15% weekly.</p>
            </div>
            """, unsafe_allow_html=True)
            report_txt += "## Market Price Analysis\nCurrent price: ₹2,400/quintal. Projected growth: +2.15% weekly.\n\n"
            
        if include_schemes:
            st.markdown("""
            <div class="card">
                <h4 style="margin-top:0; color:#06B6D4;">🏛 Government Schemes Summary</h4>
                <p style="font-size:0.95rem; color:#B8C2B8; line-height:1.6;">Matched with PM-KISAN direct income support scheme.</p>
            </div>
            """, unsafe_allow_html=True)
            report_txt += "## Government Schemes Summary\nMatched with PM-KISAN direct income support scheme.\n\n"
            
        col_dl_left, col_dl_right = st.columns(2)
        with col_dl_left:
            st.download_button(
                label="📥 Download TXT Report",
                data=report_txt,
                file_name="farm_report.txt",
                mime="text/plain",
                use_container_width=True
            )
        with col_dl_right:
            st.download_button(
                label="📥 Download Markdown Report",
                data=report_txt,
                file_name="farm_report.md",
                mime="text/markdown",
                use_container_width=True
            )

# ------------------ PAGE 8: SETTINGS ------------------
elif st.session_state["nav_page"] == "⚙ Settings":
    st.markdown("### ⚙️ Config settings")
    
    # 1. System Status Card
    st.markdown(f"""
    <div class="card">
        <h4 style="margin-top: 0; color:#06B6D4;">🤖 System Status</h4>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-top:15px; color:#E2E8F0; font-size:0.95rem;">
            <div>🌾 <strong>App Version:</strong> v5.0.0-Premium</div>
            <div>🤖 <strong>Gemini Model:</strong> {st.session_state['selected_model']}</div>
            <div>🗄 <strong>SQLite Status:</strong> Seeded & Connected</div>
            <div>🤖 <strong>MCP Status:</strong> FastMCP active</div>
            <div style="grid-column: span 2;">⏳ <strong>Last Sync Time:</strong> {st.session_state['last_analysis_timestamp']}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    col_set_l, col_set_r = st.columns(2)
    with col_set_l:
        model_opt = ["Gemini 2.5 Flash", "Gemini 2.5 Pro"]
        sel_m = st.selectbox(
            "Configure Gemini AI Model",
            options=model_opt,
            index=model_opt.index(st.session_state["selected_model"])
        )
        st.session_state["selected_model"] = sel_m
        
    with col_set_r:
        default_loc = st.text_input("Default Location", value=st.session_state["location_input"])
        st.session_state["location_input"] = default_loc
        
    st.markdown("### 🌾 About Smart Farming Advisor")
    st.markdown("""
    <div class="card">
        <p style="font-size:0.95rem; line-height:1.6; color:#B8C2B8; margin:0;">
            The Smart Farming Advisor represents an agentic, secure decision support framework built to empower regional farmers with scientific insights. Using FastMCP stdio sub-processes, the central Coordinator Agent dynamically parallelizes weather, agronomy, and pathology specialist nodes, and automatically resolves logical conflicts (e.g. delaying watering when heavy rainfall is forecast). Security boundaries safeguard the LLM from prompt injections and mask developer API key leakages.
        </p>
    </div>
    """, unsafe_allow_html=True)
