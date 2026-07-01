<div align="center">

<img src="assets/cover_page_banner.png" alt="Smart Farming Advisor Banner" width="100%"/>

# 🌾 Smart Farming Advisor

**A secure, multi-agent AI platform delivering hyper-local, weather-aware, and soil-specific agricultural insights to smallholder farmers.**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Gemini](https://img.shields.io/badge/Gemini_2.5_Flash-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-FastMCP-00B4DB?style=for-the-badge)](https://modelcontextprotocol.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

*Kaggle AI Agents Capstone 2025 — Track: Agents for Good (Agriculture & Environment)*

</div>

---

## 📋 Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Tech Stack](#-tech-stack)
- [System Architecture](#-system-architecture)
- [Multi-Agent Workflow](#-multi-agent-workflow)
- [MCP Server Integration](#-mcp-server-integration)
- [Crop Doctor Module](#-crop-doctor-module)
- [Weather Advisory](#-weather-advisory)
- [Market Intelligence](#-market-intelligence)
- [Government Schemes](#-government-schemes)
- [Security Design](#-security-design)
- [Project Structure](#-project-structure)
- [Installation](#-installation)
- [Environment Variables](#-environment-variables)
- [Running the Project](#-running-the-project)
- [Testing](#-testing)
- [Future Improvements](#-future-improvements)
- [License](#-license)
- [Acknowledgements](#-acknowledgements)

---

## 🌟 Overview

Smallholder farmers produce over **80% of the food in developing nations**, yet they operate under severe information asymmetry — relying on fragmented apps for weather, disconnected databases for soil profiles, and costly agronomists for disease diagnosis. When one tool says *water your crop* and another says *heavy rain is coming*, no existing system resolves that contradiction automatically.

**Smart Farming Advisor** bridges this gap. It is a unified, security-hardened, multi-agent advisory system that:

- Automatically **cross-references real-time weather** with crop soil databases to generate conflict-resolved recommendations
- Performs **multimodal leaf disease diagnosis** using Gemini Vision
- Delivers advice in both **English and Kannada (ಕನ್ನಡ)**
- Operates **offline** via SQLite fallback when the cloud API is unavailable
- **Blocks prompt injection** attacks and validates all numeric inputs before any LLM execution

---

## ✨ Features

| Feature | Description |
|---|---|
| 🤖 **Multi-Agent Coordination** | `CoordinatorAgent` runs Weather, Agronomy, and Crop Doctor specialists in parallel via `asyncio.gather` and performs automatic conflict resolution |
| 🔬 **Multimodal Crop Doctor** | Upload a leaf photo; Gemini Vision grades image quality, identifies pathogens, and outputs a structured 15-point diagnostic report |
| 🌦 **Weather Advisory** | Real-time 7-day forecasts from Open-Meteo, broken down into farming-specific cards (Temperature, Humidity, Wind, UV Index) with a weekly trend chart |
| 🌱 **Soil & Crop Suitability** | Matches farmer's soil pH with crop-specific tolerance ranges stored in a local SQLite database |
| 💰 **Market Intelligence** | Current Mandi price indices, weekly price charts, and AI hold/sell recommendations by state and crop |
| 🏛 **Government Schemes** | Profile-matched subsidies (PM-KISAN, PMFBY, PKVY) with eligibility details, required documents, and application steps |
| 📄 **Custom Report Compiler** | Select advisory sections and export a consolidated Markdown or text farm report |
| 🌐 **Bilingual Support** | Full English ↔ Kannada translation for queries, UI, and generated reports |
| 🔒 **Active Security Guard** | Numeric boundary validation, regex-based injection detection, semantic LLM screening, and API key redaction |
| 📴 **Offline Resilience** | Automatic fallback to local SQLite rule-based diagnostics when the Gemini API is unavailable |

---

## 🛠 Tech Stack

| Layer | Technology |
|---|---|
| **Language** | Python 3.11+ |
| **UI Framework** | Streamlit (custom dark-theme CSS) |
| **AI Model** | Google Gemini 2.5 Flash / 2.5 Pro |
| **Tool Protocol** | Model Context Protocol (FastMCP — stdio servers) |
| **Database** | SQLite 3 (offline-capable, local) |
| **Weather API** | Open-Meteo (free, no API key required) |
| **Key Libraries** | `google-generativeai`, `mcp`, `streamlit`, `requests`, `pydantic` |

---

## 📐 System Architecture

<div align="center">
  <img src="assets/architecture_diagram.png" alt="System Architecture Diagram" width="90%"/>
</div>

<br>

The application follows an **event-driven, multi-agent orchestration pattern**:

```
┌──────────────────────────────────────────┐
│         Streamlit Presentation Layer     │
└──────────────────┬───────────────────────┘
                   │ (Coordinates, Soil pH, Crop, Query, Image)
                   ▼
┌──────────────────────────────────────────┐
│            CoordinatorAgent              │◄── [Output Sanitizer]
└──────┬───────────────────────────────────┘     (Redacts API keys)
       │
       ├──► SecurityAgent (firewall)
       │       ├── Numeric Boundary Validation
       │       ├── Static Keyword Injection Check
       │       ├── Semantic LLM Injection Check
       │       └── Logs to logs/security.log
       │
       ├──► WeatherSpecialistAgent
       │       └── WeatherService MCP → Open-Meteo REST API
       │
       ├──► AgronomySpecialistAgent
       │       └── CropDBService MCP → SQLite (farming.db)
       │
       └──► CropDoctorSpecialistAgent
               ├── Gemini Vision API (primary)
               └── SQLite Disease Table (offline fallback)
```

---

## 🤖 Multi-Agent Workflow

The system is orchestrated by a single **`CoordinatorAgent`** (`src/agents/agents.py`) that manages the full advisory lifecycle:

1. **Security Gate** — Every request is first routed through `SecurityAgent`. Out-of-bounds pH, coordinates, or malicious injection patterns are blocked *before* any LLM call is made.

2. **Parallel Specialist Execution** — On a clean pass, the Coordinator concurrently launches three specialists using `asyncio.gather`:
   - `WeatherSpecialistAgent` — fetches a 7-day meteorological report
   - `AgronomySpecialistAgent` — reads crop soil and water tolerances
   - `CropDoctorSpecialistAgent` — performs visual leaf diagnostics

3. **Conflict Resolution** — The Coordinator synthesizes all three reports and resolves contradictions. **Example:** if the Agronomy Agent recommends 5 mm of daily irrigation but the Weather Agent detects heavy incoming rainfall, the final report instructs the farmer to *skip irrigation today*.

4. **Output Sanitization** — Before any text reaches the UI, the `SecurityAgent` redacts accidentally exposed API keys using regex patterns.

5. **Language Translation** — If Kannada is selected, the Coordinator passes the final English report through a Gemini translation step.

---

## 🔌 MCP Server Integration

Two FastMCP servers run as **local stdio subprocesses**, fully decoupled from the LLM:

### WeatherService (`src/mcp_servers/weather_server.py`)

Connects to the [Open-Meteo](https://open-meteo.com) REST API — **free, no key required**.

| Tool | Description |
|---|---|
| `get_weather_forecast(latitude, longitude)` | Returns current conditions and a 7-day agricultural forecast with WMO weather codes |

### CropDBService (`src/mcp_servers/crop_db_server.py`)

Queries a local seeded SQLite database (`src/database/farming.db`).

| Tool | Description |
|---|---|
| `get_crop_details(crop_name)` | Returns soil pH range, temperature limits, daily water requirements, and growth stages |
| `list_crops()` | Lists all crops in the database |
| `search_crop_recommendations(ph)` | Returns crops compatible with a given soil pH |

The MCP lifecycle (server spawn, session management, tool calls) is managed by `src/agents/mcp_client.py`.

---

## 🔬 Crop Doctor Module

The **Smart Crop Doctor** (`src/agents/crop_doctor_agent.py`) implements a full multimodal diagnostic pipeline:

1. **Image Quality Grading** — Gemini Vision evaluates whether the uploaded photo has sufficient clarity for diagnosis.
2. **Pathogen Identification** — Detects visual symptoms such as concentric rings, lesions, discolouration, or wilting patterns.
3. **15-Point Diagnostic Report** — Outputs a structured schema covering: Crop, Image Quality, Visible Symptoms, Possible Disease, Confidence, Severity, Causes, Immediate Actions, Treatment, Irrigation Advice, Fertilisation, Prevention, When to Consult an Expert, Prognosis, and Summary.
4. **Kannada Translation** — The entire 15-point report is translated when the farmer selects Kannada mode.
5. **Offline Fallback** — If the Gemini API is unavailable, the agent queries pre-seeded disease records from the local `diseases` table in `farming.db`.

---

## 🌦 Weather Advisory

The Weather Advisory page parses raw forecast data into farming-specific insights:

- **Metric Cards**: Temperature, Humidity, Wind Speed, UV Index
- **Weekly Trend Chart**: 7-day temperature range plotted as a Streamlit line chart
- **Farming Calendar**: Recommended hours for irrigation, fertilisation, and pesticide spraying based on current conditions
- **Agricultural Alerts**: Automatic warnings for heavy rainfall, drought, frost risk, and heat stress

---

## 💰 Market Intelligence

The Market Prices page provides a local Mandi price intelligence dashboard:

- Current price, yesterday's price, and the weekly average
- Highest and lowest price points of the week with a price trend chart
- **AI Hold/Sell Recommendation**: The Gemini model analyses the price trend and advises whether to sell now or wait, and identifies the best nearby Mandi

---

## 🏛 Government Schemes

Farmers enter their profile (land size, state, crop, caste category) and the advisor matches them against major Indian agricultural schemes:

- **PM-KISAN** — Direct income support (₹6,000/year)
- **PMFBY** — Pradhan Mantri Fasal Bima Yojana (crop insurance)
- **PKVY** — Paramparagat Krishi Vikas Yojana (organic farming cluster subsidy)

For each matched scheme, the system displays eligibility details, required documents, and step-by-step application guidance.

---

## 🔒 Security Design

The `SecurityAgent` (`src/security/security_agent.py`) acts as a multi-layered firewall:

| Layer | Mechanism |
|---|---|
| **Numeric Boundary Validation** | Latitude: −90 to 90 · Longitude: −180 to 180 · pH: 0 to 14. Any out-of-range value raises `SecurityAgentException` and halts the pipeline. |
| **Static Injection Detection** | Regex patterns block keywords like `ignore previous instructions`, `system override`, `reveal your system prompt`, `jailbreak`. |
| **Semantic Injection Check** | A zero-temperature Gemini call classifies whether the query is a jailbreak attempt (`YES`/`NO`). |
| **API Key Redaction** | Outgoing responses are filtered with regex to mask `AIzaSy...` (Gemini) and `sk-...` (OpenAI) key patterns. |
| **Audit Logging** | All incidents are written in structured format to `logs/security.log` with timestamps and severity levels. |

---

## 📂 Project Structure

```
smart-farming-advisor/
├── assets/
│   ├── architecture_diagram.png    # System architecture diagram
│   └── cover_page_banner.png       # Project cover banner
├── src/
│   ├── agents/
│   │   ├── agents.py               # CoordinatorAgent, WeatherSpecialistAgent, AgronomySpecialistAgent
│   │   ├── crop_doctor_agent.py    # CropDoctorSpecialistAgent (multimodal + fallback)
│   │   └── mcp_client.py           # MCP subprocess lifecycle manager
│   ├── database/
│   │   ├── db.py                   # SQLite connection helpers
│   │   ├── farming.db              # Seeded SQLite database (crops + diseases)
│   │   └── seed.py                 # Database seeding script
│   ├── mcp_servers/
│   │   ├── crop_db_server.py       # CropDBService MCP server (FastMCP)
│   │   └── weather_server.py       # WeatherService MCP server (FastMCP + Open-Meteo)
│   ├── ml/
│   │   ├── disease_classifier.py   # ML disease classifier interface
│   │   └── train_model.py          # Model training script
│   ├── security/
│   │   └── security_agent.py       # SecurityAgent (validation + logging + sanitization)
│   └── ui/
│       └── app.py                  # UI module (mirrors root entry point)
├── tests/
│   ├── test_crop_doctor.py         # Unit tests: Crop Doctor multimodal & fallback
│   └── test_smart_farming.py       # Unit tests: security, coordinator, weather
├── app.py                          # Streamlit entry point
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment variable template
└── sample_test_cases.py            # Mock scenario integration evaluator
```

---

## ⚙️ Installation

### Prerequisites

- **Python 3.11+** — [Download](https://python.org)
- **Google Gemini API Key** — [Get a free key at Google AI Studio](https://aistudio.google.com/apikey)

### 1 · Clone and set up the environment

```bash
git clone https://github.com/Pranith-g/Smart-Farming-Advisor.git
cd Smart-Farming-Advisor

# Create and activate a virtual environment
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# macOS / Linux
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2 · Configure your API key

```bash
# Copy the template
cp .env.example .env
```

Open `.env` and replace the placeholder with your actual key:

```env
GOOGLE_API_KEY=your_gemini_api_key_here
GOOGLE_GENAI_USE_VERTEXAI=False
GEMINI_MODEL=gemini-2.5-flash
```

### 3 · Seed the local database

```bash
python src/database/seed.py
```

This creates and populates `farming.db` with crop profiles and disease records used for offline fallback.

---

## 🔑 Environment Variables

| Variable | Required | Description |
|---|---|---|
| `GOOGLE_API_KEY` | ✅ Yes | Your Google Gemini API key from [AI Studio](https://aistudio.google.com/apikey) |
| `GOOGLE_GENAI_USE_VERTEXAI` | No | Set to `True` to use Vertex AI instead of the public API. Default: `False` |
| `GEMINI_MODEL` | No | Gemini model to use. Default: `gemini-2.5-flash` |

> **Note:** The Open-Meteo weather API requires **no key** — it is free and open access.

---

## 🏃 Running the Project

### Launch the Streamlit Application

```bash
streamlit run app.py
```

This opens the dashboard at `http://localhost:8501`. The app automatically spawns the Weather and Crop DB MCP servers as background subprocesses on first use.

---

## 🧪 Testing

### Unit Tests

```bash
python -m unittest discover -s tests -p "test_*.py"
```

Covers: SecurityAgent boundary checks, prompt injection detection, CoordinatorAgent conflict resolution, Crop Doctor fallback behavior, and MCP tool integration.

### Mock Scenario Evaluator

```bash
python tests/test_integration.py
```

Runs three pre-configured mock scenarios (Heavy Rainfall Conflict, Drought, Ideal Conditions) using mocked MCP servers and LLM responses to validate the full multi-agent coordination pipeline without consuming API quota.

---

## 🔭 Future Improvements

- **Edge ML Inference** — Deploy quantized TensorFlow Lite disease classification models on-device for zero-latency offline visual diagnostics
- **IoT Sensor Integration** — Connect soil moisture sensors and weather stations (Zigbee/LoRaWAN) to the Crop DB MCP server for real-time physical farm telemetry
- **Voice Interface** — Implement voice queries and synthesized spoken advisory in local dialects to support farmers with low literacy
- **Expanded Language Support** — Add Hindi, Telugu, Tamil, and other regional Indian languages
- **Real Market Data** — Integrate live Mandi price feeds via the eNAM API for accurate selling recommendations

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

---

## 🙏 Acknowledgements

- [Google Gemini API](https://ai.google.dev) — Multimodal AI model for crop diagnostics, advisory synthesis, and bilingual translation
- [Open-Meteo](https://open-meteo.com) — Free, open-source weather forecast API
- [Model Context Protocol](https://modelcontextprotocol.io) — FastMCP SDK for decoupled tool server architecture
- [Streamlit](https://streamlit.io) — Rapid Python web application framework
- [Kaggle AI Agents Capstone 2025](https://www.kaggle.com) — Course inspiration and project track

---

<div align="center">

Built with ❤️ for smallholder farmers everywhere.

</div>
