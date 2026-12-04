import os
import re
from typing import Dict, Any, List, Optional
import google.generativeai as genai
from database.db import get_db_connection

class CropDoctorSpecialistAgent:
    def __init__(self, model_name: str = "gemini-2.5-flash", api_key: Optional[str] = None):
        """
        Initializes the Crop Doctor Specialist Agent.
        Uses the Gemini model for multimodal visual disease explanation.
        """
        self.model_name = model_name
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if self.api_key:
            genai.configure(api_key=self.api_key)

    def _get_fallback_diagnosis(self, crop: str, disease: str, confidence: float, language: str) -> str:
        """
        Retrieves disease details from local SQLite database if Gemini is unavailable.
        Formats it in the 15-point Smart Crop Doctor V3 schema.
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='diseases'")
        table_exists = cursor.fetchone()
        
        # Determine confidence level text
        conf_text = "High" if language == "en" else "ಉನ್ನತ"
        severity = "Moderate" if disease.lower() != "healthy" else "N/A"
        severity_kn = "ಮಧ್ಯಮ" if disease.lower() != "healthy" else "ಅನ್ವಯಿಸುವುದಿಲ್ಲ"
            
        if not table_exists:
            conn.close()
            return self._format_generic_fallback_report(crop, disease, conf_text, severity, language)

        try:
            # Query disease details
            cursor.execute(
                "SELECT * FROM diseases WHERE LOWER(crop) = LOWER(?) AND LOWER(name) = LOWER(?)",
                (crop, disease)
            )
            row = cursor.fetchone()
            
            if not row:
                # Try finding by disease name only
                cursor.execute(
                    "SELECT * FROM diseases WHERE LOWER(name) = LOWER(?)",
                    (disease,)
                )
                row = cursor.fetchone()
                
            conn.close()
            
            if row:
                disease_info = dict(row)
                
                # Fetch translation if Kannada
                if language == "kn":
                    crop_display = crop
                    name_display = disease_info.get("name_kn") or disease_info["name"]
                    symptoms = disease_info.get("symptoms_kn") or disease_info["symptoms"]
                    causes = disease_info.get("causes_kn") or disease_info["causes"]
                    
                    immediate_actions = disease_info.get("immediate_actions_kn") or disease_info.get("treatment_kn") or "ಸೋಂಕಿತ ಭಾಗಗಳನ್ನು ತೆಗೆದುಹಾಕಿ."
                    treatment = disease_info.get("treatment_kn") or "ಶಿಫಾರಸು ಮಾಡಿದ ಔಷಧಿ ಸಿಂಪಡಿಸಿ."
                    prevention = disease_info.get("prevention_kn") or "ಬೆಳೆ ಸರದಿ ಅನುಸರಿಸಿ."
                    irrigation_advice = disease_info.get("irrigation_advice_kn") or "ಬುಡಕ್ಕೆ ಮಾತ್ರ ನೀರು ನೀಡಿ."
                    monitoring_advice = disease_info.get("monitoring_advice_kn") or "ಪ್ರತಿದಿನ ಪರಿಶೀಲಿಸಿ."
                    professional_consultation = disease_info.get("professional_consultation_kn") or "ಸ್ಥಳೀಯ ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ."
                    
                    report = (
                        f"ಬೆಳೆ: {crop_display}\n"
                        f"ಚಿತ್ರದ ಗುಣಮಟ್ಟ: ಉತ್ತಮ\n"
                        f"ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು: {symptoms}\n"
                        f"ಸಾಧ್ಯವಿರುವ ರೋಗ: {name_display} (ಪ್ರಾಥಮಿಕ ಆಫ್‌ಲೈನ್ ರೋಗನಿರ್ಣಯ)\n"
                        f"ವಿಶ್ವಾಸಾರ್ಹತೆ: {conf_text}\n"
                        f"ತೀವ್ರತೆ: {severity_kn}\n"
                        f"ಸಾಧ್ಯವಿರುವ ಕಾರಣಗಳು: {causes}\n\n"
                        f"ತಕ್ಷಣದ ಕ್ರಮಗಳು:\n* {immediate_actions}\n\n"
                        f"ಚಿಕಿತ್ಸೆ:\n* {treatment}\n\n"
                        f"ತಡೆಗಟ್ಟುವಿಕೆ:\n* {prevention}\n\n"
                        f"ನೀರಾವರಿ ಸಲಹೆ:\n* {irrigation_advice}\n\n"
                        f"ಮೇಲ್ವಿಚಾರಣೆ:\n* {monitoring_advice}\n\n"
                        f"ರಸಗೊಬ್ಬರ ಸಲಹೆ:\n* ಶಿಫಾರಸು ಮಾಡಿದ ಸಾವಯವ ಗೊಬ್ಬರ ಅಥವಾ ಎನ್‌ಪಿಕೆ ಗೊಬ್ಬರವನ್ನು ಬೆಳೆಯ ಹಂತಕ್ಕೆ ತಕ್ಕಂತೆ ಅನ್ವಯಿಸಿ.\n\n"
                        f"ವೃತ್ತಿಪರ ಸಹಾಯ:\n* {professional_consultation}\n\n"
                        f"ಹಕ್ಕುತ್ಯಾಗ:\n"
                        f"This is a preliminary AI-based agricultural analysis."
                    )
                else:
                    name_display = "Healthy" if disease_info["name"].lower() == "healthy" else disease_info["name"]
                    symptoms = disease_info["symptoms"]
                    causes = disease_info["causes"]
                    
                    immediate_actions = disease_info.get("immediate_actions") or disease_info.get("treatment") or "Remove infected plant parts."
                    treatment = disease_info.get("treatment") or "Apply copper fungicides."
                    prevention = disease_info.get("prevention") or "Practice crop rotation."
                    irrigation_advice = disease_info.get("irrigation_advice") or "Water at the base of the plant."
                    monitoring_advice = disease_info.get("monitoring_advice") or "Inspect crop leaves daily."
                    professional_consultation = disease_info.get("professional_consultation") or "Consult local extension officer."
                    
                    report = (
                        f"Crop Name: {crop}\n"
                        f"Image Quality: Good\n"
                        f"Visible Symptoms: {symptoms}\n"
                        f"Possible Disease: {name_display} (Preliminary offline diagnosis)\n"
                        f"Confidence Level: {conf_text}\n"
                        f"Severity: {severity}\n"
                        f"Causes: {causes}\n\n"
                        f"Immediate Actions:\n* {immediate_actions}\n\n"
                        f"Treatment Suggestions:\n* {treatment}\n\n"
                        f"Prevention Methods:\n* {prevention}\n\n"
                        f"Irrigation Advice:\n* {irrigation_advice}\n\n"
                        f"Monitoring Advice:\n* {monitoring_advice}\n\n"
                        f"Fertilizer Advice:\n* Apply balanced organic manure or NPK according to crop requirement.\n\n"
                        f"Expert Consultation Advice:\n* {professional_consultation}\n\n"
                        f"Disclaimer:\n"
                        f"This is a preliminary AI-based agricultural analysis."
                    )
                return report
            else:
                return self._format_generic_fallback_report(crop, disease, conf_text, severity, language)
        except Exception:
            return self._format_generic_fallback_report(crop, disease, conf_text, severity, language)

    def _format_generic_fallback_report(self, crop: str, disease: str, conf_text: str, severity: str, language: str) -> str:
        if language == "kn":
            severity_kn = "ಮಧ್ಯಮ" if disease.lower() != "healthy" else "ಅನ್ವಯಿಸುವುದಿಲ್ಲ"
            return (
                f"ಬೆಳೆ: {crop}\n"
                f"ಚಿತ್ರದ ಗುಣಮಟ್ಟ: ಉತ್ತಮ\n"
                f"ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು: ಎಲೆಗಳ ಮೇಲೆ ಕಲೆಗಳು ಅಥವಾ ಬಣ್ಣ ಕಳೆದುಕೊಳ್ಳುವುದು ಕಂಡುಬಂದಿದೆ.\n"
                f"ಸಾಧ್ಯವಿರುವ ರೋಗ: {disease} (ಪ್ರಾಥಮಿಕ ಆಫ್‌ಲೈನ್ ರೋಗನಿರ್ಣಯ)\n"
                f"ವಿಶ್ವಾಸಾರ್ಹತೆ: {conf_text}\n"
                f"ತೀವ್ರತೆ: {severity_kn}\n"
                f"ಸಾಧ್ಯವಿರುವ ಕಾರಣಗಳು: ಕೀಟ ಬಾಧೆ ಅಥವಾ ಪರಿಸರ ಒತ್ತಡ.\n\n"
                f"ತಕ್ಷಣದ ಕ್ರಮಗಳು:\n* ಪೀಡಿತ ಭಾಗಗಳನ್ನು ತೆಗೆದುಹಾಕಿ ಮತ್ತು ನಾಶಮಾಡಿ.\n\n"
                f"ಚಿಕಿತ್ಸೆ:\n* ಸಾವಯವ ಕೀಟನಾಶಕ ಅಥವಾ ಬೇವಿನ ಎಣ್ಣೆ ಸಿಂಪಡಿಸಿ.\n\n"
                f"ತಡೆಗಟ್ಟುವಿಕೆ:\n* ತೋಟದ ಉಪಕರಣಗಳನ್ನು ಸೋಂಕುರಹಿತಗೊಳಿಸಿ ಮತ್ತು ನೈರ್ಮಲ್ಯ ಕಾಪಾಡಿ.\n\n"
                f"ನೀರಾವರಿ ಸಲಹೆ:\n* ಬೆಳಗಿನ ಸಮಯದಲ್ಲಿ ಬುಡಕ್ಕೆ ಮಾತ್ರ ನೀರು ಹಾಕಿ.\n\n"
                f"ಮೇಲ್ವಿಚಾರಣೆ:\n* ರೋಗ ಹರಡುವಿಕೆಯನ್ನು ಪ್ರತಿದಿನ ಪರಿಶೀಲಿಸಿ.\n\n"
                f"ರಸಗೊಬ್ಬರ ಸಲಹೆ:\n* ಶಿಫಾರಸು ಮಾಡಿದ ಸಾವಯವ ಗೊಬ್ಬರ ಅಥವಾ ಎನ್‌ಪಿಕೆ ಗೊಬ್ಬರವನ್ನು ಬೆಳೆಯ ಹಂತಕ್ಕೆ ತಕ್ಕಂತೆ ಅನ್ವಯಿಸಿ.\n\n"
                f"ವೃತ್ತಿಪರ ಸಹಾಯ:\n* ಹೆಚ್ಚಿನ ವಿವರಗಳಿಗಾಗಿ ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ.\n\n"
                f"ಹಕ್ಕುತ್ಯಾಗ:\n"
                f"This is a preliminary AI-based agricultural analysis."
            )
        else:
            return (
                f"Crop Name: {crop}\n"
                f"Image Quality: Good\n"
                f"Visible Symptoms: Spotting or discoloration on leaf surface.\n"
                f"Possible Disease: {disease} (Preliminary offline diagnosis)\n"
                f"Confidence Level: {conf_text}\n"
                f"Severity: {severity}\n"
                f"Causes: Pathogen attack or environmental stress.\n\n"
                f"Immediate Actions:\n* Remove and isolate affected plant foliage.\n\n"
                f"Treatment Suggestions:\n* Apply broad-spectrum fungicide or organic neem oil.\n\n"
                f"Prevention Methods:\n* Sanitize tools and maintain weed-free field margins.\n\n"
                f"Irrigation Advice:\n* Irrigate at the base during early mornings.\n\n"
                f"Monitoring Advice:\n* Inspect crop spacing and lower foliage daily.\n\n"
                f"Fertilizer Advice:\n* Apply balanced organic manure or NPK according to crop requirement.\n\n"
                f"Expert Consultation Advice:\n* Consult local extension agronomists.\n\n"
                f"Disclaimer:\n"
                f"This is a preliminary AI-based agricultural analysis."
            )

    async def diagnose_disease(
        self,
        image_bytes: Optional[bytes] = None,
        language: str = "en",
        crop: str = "Tomato",
        disease: str = "Healthy",
        selected_model: str = "gemini-2.5-flash"
    ) -> str:
        """
        Orchestrates Gemini Vision to analyze the leaf image and compile the final report.
        """
        if not image_bytes or len(image_bytes) == 0:
            raise ValueError("No image uploaded.")

        if not self.api_key:
            print("[DEBUG] Gemini model offline. Running database-backed fallback.")
            return self._get_fallback_diagnosis(crop, disease, 0.8, language)

        try:
            # Recreate/initialize the model dynamically based on requested selected_model
            model = genai.GenerativeModel(
                selected_model,
                system_instruction=(
                    "You are an expert Agricultural Phytopathologist (Crop Doctor). Your job is to analyze "
                    "crop leaf images, evaluate image quality, identify crop visible symptoms, determine possible diseases, "
                    "and recommend treatment, irrigation, fertilizer, and monitoring advice in a structured report.\n\n"
                    "Crucial Guidelines:\n"
                    "- Never claim a disease with absolute certainty. Always use hedging phrases such as: "
                    "'Possible disease', 'Likely symptoms', 'Preliminary diagnosis', 'Consult agricultural expert'.\n"
                    "- Use words like: possible, likely, suspected. Do NOT use words like: definitely, confirmed.\n"
                    "- Evaluate image quality as: Good, Moderate, or Poor. If the image is blurry, dark, low resolution, "
                    "or only contains partial leaf/multiple leaves, categorize as Poor and request a clearer image.\n"
                    "- Restrict analysis to the specified crop type. Do not diagnose diseases unrelated to that crop.\n"
                    "- The confidence level must be specified as: High, Medium, or Low. Never output percentages (like 95%, 97%, 99%)."
                )
            )
        except Exception as e:
            print(f"[DEBUG] Error initializing Gemini Model: {e}. Executing fallback.")
            return self._get_fallback_diagnosis(crop, disease, 0.8, language)

        if language == "kn":
            layout_headers = (
                "ಬೆಳೆ: [Crop Name]\n"
                "ಚಿತ್ರದ ಗುಣಮಟ್ಟ: [Good/Moderate/Poor]\n"
                "ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು: [Observed Symptoms]\n"
                "ಸಾಧ್ಯವಿರುವ ರೋಗ: [Possible Disease Name or Healthy]\n"
                "ವಿಶ್ವಾಸಾರ್ಹತೆ: [High/Medium/Low]\n"
                "ತೀವ್ರತೆ: [Mild/Moderate/Severe or N/A]\n"
                "ಸಾಧ್ಯವಿರುವ ಕಾರಣಗಳು: [Possible Causes]\n\n"
                "ತಕ್ಷಣದ ಕ್ರಮಗಳು:\n"
                "* [Immediate Actions]\n\n"
                "ಚಿಕಿತ್ಸೆ:\n"
                "* [Treatment Suggestions]\n\n"
                "ತಡೆಗಟ್ಟುವಿಕೆ:\n"
                "* [Prevention Methods]\n\n"
                "ನೀರಾವರಿ ಸಲಹೆ:\n"
                "* [Irrigation Advice]\n\n"
                "ಮೇಲ್ವಿಚಾರಣೆ:\n"
                "* [Monitoring Advice]\n\n"
                "ರಸಗೊಬ್ಬರ ಸಲಹೆ:\n"
                "* [Fertilizer Advice]\n\n"
                "ವೃತ್ತಿಪರ ಸಹಾಯ:\n"
                "* [Expert Consultation Advice]\n\n"
                "ಹಕ್ಕುತ್ಯಾಗ:\n"
                "This is a preliminary AI-based agricultural analysis."
            )
            language_instruction = "Output strictly in Kannada (ಕನ್ನಡ). Translate both the values and the titles."
            poor_quality_message = (
                "ಬೆಳೆ: [Crop Name]\n"
                "ಚಿತ್ರದ ಗುಣಮಟ್ಟ: Poor\n"
                "ದಯವಿಟ್ಟು ಸ್ಪಷ್ಟವಾದ ಚಿತ್ರವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ."
            )
        else:
            layout_headers = (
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
                "* [Bullet points]\n\n"
                "Monitoring Advice:\n"
                "* [Bullet points]\n\n"
                "Fertilizer Advice:\n"
                "* [Bullet points]\n\n"
                "Expert Consultation Advice:\n"
                "* [Bullet points]\n\n"
                "Disclaimer:\n"
                "This is a preliminary AI-based agricultural analysis."
            )
            language_instruction = "Output strictly in English."
            poor_quality_message = (
                "Crop Name: [Crop Name]\n"
                "Image Quality: Poor\n"
                "Please upload a clearer image."
            )
        
        prompt = (
            "Analyze this crop leaf image.\n"
            f"The farmer indicates that this crop is likely {crop}.\n"
            f"Analyze only diseases commonly found in {crop} plants. Do not guess unrelated crops.\n"
            "Never claim a disease with absolute certainty. Use hedging terms like 'possible', 'likely', or 'suspected'. Do NOT use 'definitely' or 'confirmed'.\n"
            "First, evaluate the image quality (Good/Moderate/Poor). If the image is blurry, dark, low resolution, or contains partial leaf/multiple leaves, set quality to Poor.\n"
            "If the quality is Poor, your entire output must be exactly:\n"
            f"{poor_quality_message}\n\n"
            "Otherwise, proceed with analysis. Output must strictly match the following 15-point layout structure (do not add any markdown headings or bold words inside the list items):\n"
            f"{layout_headers}\n\n"
            f"{language_instruction}"
        )

        try:
            img_part = {
                "mime_type": "image/jpeg",
                "data": image_bytes
            }
            response = model.generate_content([prompt, img_part])
            return response.text.strip()
            
        except Exception as e:
            print(f"[DEBUG] Gemini API failed during crop doctor diagnosis: {e}. Executing fallback.")
            return self._get_fallback_diagnosis(crop, disease, 0.8, language)

    async def diagnose_disease_text(
        self,
        crop: Optional[str],
        query: str,
        language: str = "en",
        selected_model: str = "gemini-2.5-flash"
    ) -> str:
        """
        Analyzes a text-based disease/pest query using Gemini or a local fallback.
        """
        if not self.api_key:
            return self._get_fallback_disease_text(crop, query, language)
            
        try:
            model = genai.GenerativeModel(
                selected_model,
                system_instruction=(
                    "You are an expert Agricultural Phytopathologist (Crop Doctor). Your job is to analyze "
                    "crop leaf queries, identify crop visible symptoms, determine possible diseases, "
                    "and recommend treatment, irrigation, fertilizer, and monitoring advice in a structured report.\n\n"
                    "Crucial Guidelines:\n"
                    "- Never claim a disease with absolute certainty. Always use hedging phrases such as: "
                    "'Possible disease', 'Likely symptoms', 'Preliminary diagnosis', 'Consult agricultural expert'.\n"
                    "- Use words like: possible, likely, suspected. Do NOT use words like: definitely, confirmed.\n"
                    "- Restrict analysis to the specified crop type. Do not diagnose diseases unrelated to that crop.\n"
                    "- The confidence level must be specified as: High, Medium, or Low. Never output percentages (like 95%, 97%, 99%)."
                )
            )
        except Exception:
            return self._get_fallback_disease_text(crop, query, language)
            
        if language == "kn":
            layout_headers = (
                "ಬೆಳೆ: [Crop Name]\n"
                "ಚಿತ್ರದ ಗುಣಮಟ್ಟ: Good\n"
                "ಕಂಡುಬಂದ ಲಕ್ಷಣಗಳು: [Observed Symptoms]\n"
                "ಸಾಧ್ಯವಿರುವ ರೋಗ: [Possible Disease Name]\n"
                "ವಿಶ್ವಾಸಾರ್ಹತೆ: [High/Medium/Low]\n"
                "ತೀವ್ರತೆ: [Mild/Moderate/Severe or N/A]\n"
                "ಸಾಧ್ಯವಿರುವ ಕಾರಣಗಳು: [Possible Causes]\n\n"
                "ತಕ್ಷಣದ ಕ್ರಮಗಳು:\n"
                "* [Immediate Actions]\n\n"
                "ಚಿಕಿತ್ಸೆ:\n"
                "* [Treatment Suggestions]\n\n"
                "ತಡೆಗಟ್ಟುವಿಕೆ:\n"
                "* [Prevention Methods]\n\n"
                "ನೀರಾವರಿ ಸಲಹೆ:\n"
                "* [Irrigation Advice]\n\n"
                "ಮೇಲ್ವಿಚಾರಣೆ:\n"
                "* [Monitoring Advice]\n\n"
                "ರಸಗೊಬ್ಬರ ಸಲಹೆ:\n"
                "* [Fertilizer Advice]\n\n"
                "ವೃತ್ತಿಪರ ಸಹಾಯ:\n"
                "* [Expert Consultation Advice]\n\n"
                "ಹಕ್ಕುತ್ಯಾಗ:\n"
                "This is a preliminary AI-based agricultural analysis."
            )
            language_instruction = "Output strictly in Kannada (ಕನ್ನಡ). Translate both the values and the titles."
        else:
            layout_headers = (
                "Crop Name: [Crop Name]\n"
                "Image Quality: Good\n"
                "Visible Symptoms: [Observed Symptoms]\n"
                "Possible Disease: [Possible Disease Name]\n"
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
                "* [Bullet points]\n\n"
                "Monitoring Advice:\n"
                "* [Bullet points]\n\n"
                "Fertilizer Advice:\n"
                "* [Bullet points]\n\n"
                "Expert Consultation Advice:\n"
                "* [Bullet points]\n\n"
                "Disclaimer:\n"
                "This is a preliminary AI-based agricultural analysis."
            )
            language_instruction = "Output strictly in English."
        
        prompt = (
            f"The farmer is asking a disease/pest related question about their crop ({crop or 'not specified'}).\n"
            f"Question: '{query}'\n\n"
            "Please provide a detailed advisory explaining symptoms, causes, immediate actions, prevention, irrigation, monitoring, and fertilizer.\n"
            "Output must strictly match the following 15-point layout structure:\n"
            f"{layout_headers}\n\n"
            f"{language_instruction}"
        )
        try:
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception:
            return self._get_fallback_disease_text(crop, query, language)

    def _get_fallback_disease_text(self, crop: Optional[str], query: str, language: str = "en") -> str:
        crop_clean = crop.lower().strip() if crop else ""
        query_lower = query.lower()
        
        target_crop = crop or "General"
        target_disease = "General Concern"
        
        if "tomato" in crop_clean or "tomato" in query_lower or "ಟೊಮೆಟೊ" in query_lower:
            target_crop = "Tomato"
            if "late blight" in query_lower or "blight" in query_lower or "ರೋಗ" in query_lower or "ಒಣಗುತ್ತಿದೆ" in query_lower:
                target_disease = "Late Blight"
            else:
                target_disease = "Healthy"
        elif "potato" in crop_clean or "potato" in query_lower or "ಆಲೂಗಡ್ಡೆ" in query_lower:
            target_crop = "Potato"
            target_disease = "Early Blight"
        elif "rice" in crop_clean or "rice" in query_lower or "ಭತ್ತ" in query_lower:
            target_crop = "Rice"
            target_disease = "Blast"
        
        return self._get_fallback_diagnosis(target_crop, target_disease, 0.7, language)
