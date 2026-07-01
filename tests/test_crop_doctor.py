import unittest
import sys
import os
from unittest.mock import MagicMock, patch, AsyncMock

# Ensure src directory is in path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(PROJECT_ROOT, "src"))

from agents.crop_doctor_agent import CropDoctorSpecialistAgent
from agents.agents import CoordinatorAgent
from database.db import get_db_connection

class TestCropDoctorModule(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Instantiate agent for testing (offline mode by default or mocked)
        self.agent = CropDoctorSpecialistAgent(api_key=None)

    def test_database_connection(self):
        """
        Verify that database queries for disease definitions return seeded data.
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM diseases WHERE crop = 'Tomato' AND name = 'Early Blight'")
        row = cursor.fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["name"], "Early Blight")
        self.assertIsNotNone(row["name_kn"])

    def test_healthy_leaf_diagnose_fallback(self):
        """
        Verify that fallback diagnosis for Healthy Leaf returns correct low-risk structured output.
        """
        # Test English report
        report_en = self.agent._get_fallback_diagnosis("Tomato", "Healthy", 0.95, "en")
        self.assertIn("Crop Name: Tomato", report_en)
        self.assertIn("Image Quality: Good", report_en)
        self.assertIn("Possible Disease: Healthy (Preliminary offline diagnosis)", report_en)
        self.assertIn("Severity: N/A", report_en)
        self.assertIn("Immediate Actions:", report_en)
        self.assertIn("Fertilizer Advice:", report_en)

        # Test Kannada report
        report_kn = self.agent._get_fallback_diagnosis("Tomato", "Healthy", 0.95, "kn")
        self.assertIn("ಬೆಳೆ: Tomato", report_kn)
        self.assertIn("ಚಿತ್ರದ ಗುಣಮಟ್ಟ: ಉತ್ತಮ", report_kn)
        self.assertIn("ಸಾಧ್ಯವಿರುವ ರೋಗ: ಆರೋಗ್ಯಕರ (ಪ್ರಾಥಮಿಕ ಆಫ್‌ಲೈನ್ ರೋಗನಿರ್ಣಯ)", report_kn)
        self.assertIn("ತೀವ್ರತೆ: ಅನ್ವಯಿಸುವುದಿಲ್ಲ", report_kn)
        self.assertIn("ರಸಗೊಬ್ಬರ ಸಲಹೆ:", report_kn)

    def test_diseased_leaf_diagnose_fallback(self):
        """
        Verify that fallback diagnosis for Diseased Leaf returns correct structured details.
        """
        report_en = self.agent._get_fallback_diagnosis("Tomato", "Early Blight", 0.91, "en")
        self.assertIn("Crop Name: Tomato", report_en)
        self.assertIn("Possible Disease: Early Blight (Preliminary offline diagnosis)", report_en)
        self.assertIn("Severity: Moderate", report_en)
        self.assertIn("Immediate Actions:", report_en)
        self.assertIn("Treatment Suggestions:", report_en)

    async def test_empty_image_handling(self):
        """
        Verify that empty image data raises ValueError.
        """
        with self.assertRaises(ValueError):
            await self.agent.diagnose_disease(image_bytes=None, language="en")
        
        with self.assertRaises(ValueError):
            await self.agent.diagnose_disease(image_bytes=b"", language="en")

    @patch("google.generativeai.GenerativeModel")
    async def test_gemini_vision_response_received(self, mock_genai_model):
        """
        Verify that Gemini Vision API is called with correct image parts and returns structured 15-point report.
        """
        mock_model_instance = MagicMock()
        mock_genai_model.return_value = mock_model_instance
        
        mock_response = MagicMock()
        mock_response.text = (
            "Crop Name: Tomato\n"
            "Image Quality: Good\n"
            "Visible Symptoms: Concentric brown rings on leaves.\n"
            "Possible Disease: Early Blight\n"
            "Confidence Level: High\n"
            "Severity: Moderate\n"
            "Causes: Alternaria solani fungus\n\n"
            "Immediate Actions:\n"
            "* Remove lower leaves\n\n"
            "Treatment Suggestions:\n"
            "* Spray copper fungicide\n\n"
            "Prevention Methods:\n"
            "* Crop rotation\n\n"
            "Irrigation Advice:\n"
            "* Water at base\n\n"
            "Monitoring Advice:\n"
            "* Daily leaf checks\n\n"
            "Fertilizer Advice:\n"
            "* Apply NPK fertilizer\n\n"
            "Expert Consultation Advice:\n"
            "* Seek extension officer\n\n"
            "Disclaimer:\n"
            "This is a preliminary AI-based agricultural analysis."
        )
        mock_model_instance.generate_content.return_value = mock_response
        
        # Initialize agent with mock model configured
        agent = CropDoctorSpecialistAgent(api_key="MOCK_KEY")
        
        with patch("google.generativeai.GenerativeModel", return_value=mock_model_instance):
            report = await agent.diagnose_disease(image_bytes=b"fake_image_bytes", language="en")
        
        self.assertIn("Crop Name: Tomato", report)
        self.assertIn("Image Quality: Good", report)
        self.assertIn("Possible Disease: Early Blight", report)
        self.assertIn("Severity: Moderate", report)
        self.assertIn("Irrigation Advice:", report)
        self.assertIn("Fertilizer Advice:", report)

    @patch("google.generativeai.GenerativeModel")
    async def test_gemini_api_failure_fallback(self, mock_genai_model):
        """
        Verify that if the Gemini API fails/throws exception, the agent falls back gracefully to SQLite database report.
        """
        mock_model_instance = MagicMock()
        mock_genai_model.return_value = mock_model_instance
        mock_model_instance.generate_content.side_effect = Exception("API quota exceeded")
        
        agent = CropDoctorSpecialistAgent(api_key="MOCK_KEY")
        
        with patch("google.generativeai.GenerativeModel", return_value=mock_model_instance):
            # Should fallback to database diagnosis for Tomato Early Blight (instead of healthy tomato defaults)
            report = await agent.diagnose_disease(image_bytes=b"fake_image_bytes", language="en", crop="Tomato", disease="Early Blight")
        
        self.assertIn("Crop Name: Tomato", report)
        self.assertIn("Possible Disease: Early Blight (Preliminary offline diagnosis)", report)
        self.assertIn("Severity: Moderate", report)
        self.assertIn("Disclaimer:", report)

    async def test_custom_crop_disease_diagnose_fallback(self):
        """
        Verify that diagnose_disease fallback path respects custom crop and disease.
        """
        agent = CropDoctorSpecialistAgent(api_key=None)
        report = await agent.diagnose_disease(image_bytes=b"fake_image", language="en", crop="Potato", disease="Late Blight")
        self.assertIn("Crop Name: Potato", report)
        self.assertIn("Possible Disease: Late Blight (Preliminary offline diagnosis)", report)
        self.assertIn("Severity: Moderate", report)

    @patch("google.generativeai.GenerativeModel")
    async def test_poor_image_quality(self, mock_genai_model):
        """
        Verify that if image quality is evaluated as Poor, the model requests a clearer image.
        """
        mock_model_instance = MagicMock()
        mock_genai_model.return_value = mock_model_instance
        
        mock_response = MagicMock()
        mock_response.text = (
            "Crop Name: Tomato\n"
            "Image Quality: Poor\n"
            "Please upload a clearer image."
        )
        mock_model_instance.generate_content.return_value = mock_response
        
        agent = CropDoctorSpecialistAgent(api_key="MOCK_KEY")
        
        with patch("google.generativeai.GenerativeModel", return_value=mock_model_instance):
            report = await agent.diagnose_disease(image_bytes=b"fake_image_bytes", language="en", crop="Tomato")
            
        self.assertIn("Image Quality: Poor", report)
        self.assertIn("Please upload a clearer image.", report)

    @patch("google.generativeai.GenerativeModel")
    async def test_weather_and_agronomy_integration(self, mock_genai_model):
        """
        Verify that CoordinatorAgent integrates Weather and Agronomy analysis in parallel
        and generates a combined report.
        """
        coordinator = CoordinatorAgent(api_key="MOCK_KEY")
        
        # Mock Specialist Agents
        coordinator.crop_doctor_agent.diagnose_disease = AsyncMock(return_value="""
Crop Name: Tomato
Image Quality: Good
Visible Symptoms: concentric brown rings
Possible Disease: Early Blight
Confidence Level: High
Severity: Moderate
Causes: Alternaria solani fungus
Immediate Actions:
* Remove lower leaves
Treatment Suggestions:
* Spray copper fungicide
Prevention Methods:
* Crop rotation
Irrigation Advice:
* Water at base
Monitoring Advice:
* Daily leaf checks
Fertilizer Advice:
* Apply NPK fertilizer
Expert Consultation Advice:
* Seek extension officer
Disclaimer:
This is a preliminary AI-based agricultural analysis.
""")
        
        coordinator.weather_agent.analyze_weather = AsyncMock(return_value="Weather Warning: High humidity detected in Bangalore.")
        coordinator.agronomy_agent.analyze_crop_suitability = AsyncMock(return_value="Agronomy Suggestions: Soil is suitable. Apply potash-rich organic fertilizers.")
        
        mock_coord_model = MagicMock()
        mock_response = MagicMock()
        mock_response.text = """
Crop Name: Tomato
Image Quality: Good
Visible Symptoms: Concentric brown rings
Possible Disease: Early Blight
Confidence Level: High
Severity: Moderate
Causes: Alternaria solani fungus

Immediate Actions:
* Remove lower leaves

Treatment Suggestions:
* Spray copper fungicide

Prevention Methods:
* Crop rotation

Irrigation Advice:
* Water at base
* Heavy humidity detected in Bangalore. Reduce watering frequency.

Monitoring Advice:
* Daily leaf checks

Fertilizer Advice:
* Apply potash-rich organic fertilizers.

Expert Consultation Advice:
* Seek extension officer

Disclaimer:
This is a preliminary AI-based agricultural analysis.
"""
        mock_coord_model.generate_content.return_value = mock_response
        
        with patch("google.generativeai.GenerativeModel", return_value=mock_coord_model):
            report = await coordinator.generate_crop_doctor_report(
                image_bytes=b"fake_image",
                language="en",
                crop_name="Tomato",
                disease_name="Early Blight",
                selected_model="gemini-2.5-flash",
                latitude=12.97,
                longitude=77.59,
                ph=6.5
            )
            
        self.assertIn("Crop Name: Tomato", report)
        self.assertIn("Heavy humidity detected", report)
        self.assertIn("potash-rich", report)
        coordinator.crop_doctor_agent.diagnose_disease.assert_called_once()
        coordinator.weather_agent.analyze_weather.assert_called_once_with(12.97, 77.59)
        coordinator.agronomy_agent.analyze_crop_suitability.assert_called_once_with("Tomato", "Loamy", 6.5)

if __name__ == "__main__":
    unittest.main()
