# Submission Writeup — Smart Farming Advisor 🌾

**Kaggle AI Agents Capstone 2026 · Track: Agents for Good (Agriculture & Environment)**
**GitHub Repository:** https://github.com/Pranith-g/Smart-Farming-Advisor

---

## 1. Problem Statement

Smallholder farmers produce over 80% of the food in developing nations yet operate under severe information asymmetry. Three acute problems drive crop losses and wasted resources every season:

1. **Fragmented data silos.** Weather apps, soil databases, disease identification tools, and market price platforms operate independently. A soil guide may recommend irrigating five millimetres today while a weather service simultaneously forecasts heavy rainfall — with no system to reconcile the conflict, the farmer follows one source and makes the wrong decision.

2. **Language and literacy barriers.** Agronomic advice is overwhelmingly in English, excluding millions of Kannada-speaking and other regional-language farmers across South India.

3. **Connectivity-dependent advice.** Cloud-only solutions fail when network access is limited or API quotas are exhausted — precisely the conditions prevalent in rural India.

No existing tool integrates weather forecasting, soil agronomy, visual crop diagnostics, market intelligence, and government scheme matching in a single, conflict-resolving, bilingual system with offline resilience.

---

## 2. Project Overview

The **Smart Farming Advisor** is a unified, security-hardened, multi-agent AI platform built on Google Gemini 2.5 Flash that delivers hyper-local, weather-aware, soil-specific agricultural guidance. It is built as a Streamlit SaaS dashboard powered by an asynchronous Python multi-agent backend using the Model Context Protocol (MCP) for decoupled tool integration.

**Core capabilities delivered:**
- Automated conflict resolution between weather forecasts and agronomic recommendations
- Multimodal leaf disease diagnosis with a 15-point structured report
- Full English ↔ Kannada bilingual translation of all advisory outputs
- Offline fallback via local SQLite for all three specialist domains
- Active security screening before any LLM execution
- Market price intelligence and government subsidy matching

---

## 3. Solution Architecture

```
┌─────────────────────────────────────┐
│     Streamlit Presentation Layer    │
└──────────────────┬──────────────────┘
                   │ (Location, pH, Crop, Query, Image)
                   ▼
┌─────────────────────────────────────┐
│         CoordinatorAgent            │◄── Output Sanitizer (API key redaction)
└──────┬──────────────────────────────┘
       │
       ├──► SecurityAgent (firewall — runs before any LLM call)
       │       ├── Numeric boundary validation (pH, lat, lon)
       │       ├── Static keyword injection detection (8 patterns)
       │       ├── Semantic LLM injection screening (temperature=0.0)
       │       └── Structured audit log → logs/security.log
       │
       ├──► WeatherSpecialistAgent ──► WeatherService MCP → Open-Meteo API
       ├──► AgronomySpecialistAgent ──► CropDBService MCP → SQLite (farming.db)
       └──► CropDoctorSpecialistAgent ──► Gemini Vision API │ SQLite fallback
```

The flow is event-driven and asynchronous: specialists run in parallel via `asyncio.gather`, their reports are merged by the Coordinator, and the output is sanitized before reaching the UI.

---

## 4. Multi-Agent System

The system implements a **1-orchestrator + 3-specialist** architecture across five Python classes in `src/agents/`:

### CoordinatorAgent (`src/agents/agents.py`)
The central orchestrator. It manages the full request lifecycle: security validation → parallel specialist dispatch → synthesis → conflict resolution → translation → output sanitization. Its most important behaviour is **conflict resolution**: if `AgronomySpecialistAgent` recommends irrigation and `WeatherSpecialistAgent` detects incoming rainfall, the Coordinator explicitly overrides to protect against root rot and water waste. A `classify_query()` function analyses the farmer's query against 90+ keywords across five categories (Weather, Irrigation, Soil, Disease, Pest — including Kannada-language keywords) to select only the relevant specialists for each request, avoiding unnecessary API calls.

### WeatherSpecialistAgent
Configured with a domain-specific agricultural meteorologist system prompt. Fetches a 7-day forecast via the Weather MCP server and generates structured agricultural alerts (heavy rain, drought, frost, heat stress). Includes a local rule-based fallback that parses WMO weather codes without an LLM call when the Gemini API is unavailable.

### AgronomySpecialistAgent
Configured as a crop consultant and soil scientist. Queries the Crop DB MCP server to retrieve pH tolerances, water requirements, and temperature ranges for the farmer's chosen crop, then evaluates the farmer's soil parameters against those tolerances. Includes a local pH-comparison fallback.

### CropDoctorSpecialistAgent (`src/agents/crop_doctor_agent.py`)
Handles multimodal visual disease diagnosis via Gemini Vision. Generates a structured 15-point diagnostic report covering: image quality grade, visible symptoms, pathogen identification, confidence level, severity, causes, immediate actions, treatment, irrigation adjustments, fertilisation, prevention, prognosis, when to consult an expert, and summary. Falls back to local SQLite `diseases` table records when the API is unavailable.

**No human-in-the-loop pause is required** in the current advisory flow — all inputs are either validated (numeric) or screened (text), and the system returns a deterministic advisory. A HITL step is identified as a future enhancement for market sell/hold decisions that exceed a configurable confidence threshold.

---

## 5. MCP Server Integration

Two FastMCP servers run as **local stdio subprocesses** managed by `src/agents/mcp_client.py`, fully decoupling tool execution from the LLM.

### WeatherService (`src/mcp_servers/weather_server.py`)
Connects to the Open-Meteo REST API (free, no key required).

| Tool | Signature | Purpose |
|------|-----------|---------|
| `get_weather_forecast` | `(latitude: float, longitude: float) → str` | Returns current conditions and 7-day agricultural forecast with WMO weather code interpretation |

### CropDBService (`src/mcp_servers/crop_db_server.py`)
Queries a local seeded SQLite database (`src/database/farming.db`) containing 10 crops and multiple disease records.

| Tool | Signature | Purpose |
|------|-----------|---------|
| `get_crop_details` | `(crop_name: str) → str` | Returns pH range, temperature limits, daily water requirement, growth stages |
| `list_crops` | `() → str` | Lists all supported crops |
| `search_crop_recommendations` | `(ph: float) → str` | Returns pH-compatible crop suggestions |

Both MCP servers validate their own inputs independently (coordinate bounds, pH range) before querying external services, adding a tool-layer defence-in-depth layer.

---

## 6. Gemini AI Integration

The project uses `google-generativeai` with `gemini-2.5-flash` as the default model across all agents. Each agent has a **domain-specific system instruction** that constrains its reasoning to its specialist role:

- `WeatherSpecialistAgent` — instructed as an agricultural meteorologist
- `AgronomySpecialistAgent` — instructed as a crop consultant and soil scientist
- `CoordinatorAgent` — instructed as a synthesis and conflict-resolution orchestrator
- `SecurityAgent` — uses a zero-temperature (`temperature=0.0`) Gemini call for deterministic YES/NO injection classification
- `CropDoctorSpecialistAgent` — uses Gemini Vision's multimodal capability with image bytes and a detailed 15-point schema prompt

The Gemini model also drives **Kannada translation**: when the Coordinator detects Kannada Unicode characters (U+0C80–U+0CFF) in the farmer's query, it passes the final English advisory through a translation step, producing fully localised output including Kannada section headings.

---

## 7. Crop Doctor Module

The Crop Doctor is the most innovative component. Its pipeline:

1. **Image quality grading** — Gemini Vision evaluates focus, lighting, and crop visibility before diagnosis
2. **Pathogen identification** — Detects visual markers such as concentric ring patterns (Early Blight), lesions, discolouration, and wilting
3. **15-point report generation** — Structured schema output covering the full diagnostic and treatment pathway
4. **Bilingual output** — Kannada translation of all headings and recommendations
5. **Offline fallback** — Queries the `diseases` SQLite table populated by `src/database/seed.py` for pre-seeded disease profiles including treatment, prevention, and prognosis data

This module enables a farmer with a basic smartphone to receive expert-level plant pathology assessment with zero agronomist involvement.

---

## 8. Weather Advisory

Beyond raw forecast data, the weather pipeline generates farm-specific actionable outputs:

- **Temperature Cards** — current temperature, humidity, wind speed, UV index
- **7-day trend chart** — plotted as a Streamlit line chart
- **Farming calendar** — recommended hours for irrigation, fertilisation, and pesticide application based on current conditions
- **Agricultural alerts** — auto-generated warnings for heavy rainfall (waterlogging risk), drought (irrigation urgency), frost (crop cover recommendations), and heat stress (shade and watering guidance)

The most important weather output is the **conflict resolution signal** fed to the CoordinatorAgent: if forecasted precipitation exceeds crop daily water requirements, the Coordinator overrides irrigation recommendations accordingly.

---

## 9. Market Intelligence

The Market Prices module provides a local Mandi price intelligence dashboard. For a selected crop and state, it displays: current price, yesterday's price, weekly average, highest and lowest price points with a trend chart, and an AI hold/sell recommendation. The Gemini model analyses the weekly price trend and advises whether selling now or waiting maximises return, identifying the best nearby Mandi for the farmer.

---

## 10. Security Design

The `SecurityAgent` (`src/security/security_agent.py`) implements four independent control layers:

| Layer | Mechanism | Coverage |
|-------|-----------|---------|
| Numeric boundary validation | Raises `SecurityAgentException` for pH outside 0–14, latitude outside ±90, longitude outside ±180 | All advisory inputs |
| Static injection detection | 8 regex patterns targeting `ignore previous instructions`, `system override`, `reveal your system prompt`, `jailbreak`, and variants | All free-text queries |
| Semantic injection screening | Zero-temperature Gemini classification returning YES/NO for jailbreak intent | All queries that pass static checks |
| Output sanitization | Regex redaction of `AIzaSy...` (Gemini) and `sk-...` (OpenAI) key patterns | All outgoing LLM responses |

Every security event is written to `logs/security.log` with a structured timestamp and severity level. The `logs/` directory is created at runtime and excluded from git, ensuring no operational data leaks into version control.

---

## 11. Technical Implementation

**Stack:** Python 3.11+, Streamlit, Google Gemini 2.5 Flash (`google-generativeai`), FastMCP (`mcp`), SQLite 3, `requests`, `pydantic`, `asyncio`

**Key implementation patterns:**
- `asyncio.gather()` for parallel specialist execution with per-task exception isolation
- FastMCP stdio subprocess transport for fully decoupled tool servers
- `classify_query()` with 90+ bilingual keywords for intelligent agent routing
- Kannada Unicode range detection (`U+0C80–U+0CFF`) for automatic language switching
- SQLite-backed three-tier fallback: Gemini Vision → SQLite disease records → generic structured report

**Test suite:** 17 unit tests across `tests/test_crop_doctor.py`, `tests/test_smart_farming.py`, and `tests/test_integration.py` covering security boundary checks, injection detection, API key redaction, coordinator conflict resolution, and Crop Doctor fallback behaviour. All 17 tests pass.

---

## 12. Challenges

**Challenge 1 — Conflict resolution without explicit agent communication.** Specialists run in parallel and return independent reports with no awareness of each other. The Coordinator must synthesise contradictory recommendations (e.g. water now vs. rain incoming) from plain text. This was solved by writing the Coordinator's system prompt as an explicit arbitration mandate with concrete irrigation override examples.

**Challenge 2 — Offline resilience at every layer.** The Gemini API free-tier imposes rate limits that can be hit mid-session. Rather than failing, each agent implements its own fallback: rule-based weather parsing, local SQLite crop comparisons, and database-backed disease profiles. This required maintaining the SQLite schema as a first-class concern rather than an afterthought.

**Challenge 3 — Kannada bilingual accuracy.** Kannada-language queries contain agricultural vocabulary not in standard NLP keyword lists. The solution was dual-mode detection: Unicode range check for language identification and a 30-term Kannada keyword glossary for query classification.

---

## 13. Results

The system reliably delivers the following verified outcomes:

- **Conflict resolution:** When `WeatherSpecialistAgent` detects heavy rainfall and `AgronomySpecialistAgent` recommends irrigation, the CoordinatorAgent correctly overrides to delay irrigation in 100% of mock scenario tests.
- **Security:** All 5 static injection patterns blocked; semantic classifier blocks novel injection attempts at `temperature=0.0`; API key redaction confirmed via test fixture.
- **Offline resilience:** All three specialist agents produce structured output without any Gemini API call when mocked to fail.
- **Test suite:** 17/17 unit tests passing across all modules.
- **Bilingual output:** Full Kannada translation verified for Farm Advisor and Crop Doctor reports.

---

## 14. Future Improvements

- **Edge ML inference** — Deploy quantized TensorFlow Lite disease classification models on-device for zero-latency offline visual diagnosis
- **IoT sensor integration** — Connect soil moisture and weather sensors (Zigbee/LoRaWAN) to the Crop DB MCP server for real-time physical telemetry
- **Voice interface** — Synthesised spoken advisory in local dialects for low-literacy farmers
- **Live Mandi feeds** — Integrate the eNAM API for real-time market price data
- **Human-in-the-loop sell decisions** — Add a `RequestInput` HITL pause for high-value market decisions above a configurable threshold

---

## 15. Impact / Value Statement

The Smart Farming Advisor directly addresses three of the most persistent barriers that prevent technology from reaching smallholder farmers: data fragmentation, language exclusion, and connectivity dependence. By combining multi-agent orchestration, FastMCP tool decoupling, Gemini Vision diagnostics, and a three-tier offline fallback into a single unified platform, it provides the equivalent of a weather station, agronomist, plant pathologist, market analyst, and government scheme advisor — all available on a single screen in the farmer's own language, with or without internet connectivity.

The architecture is designed to scale: new specialist agents (pest management, carbon credits, IoT telemetry) can be added as additional MCP tools without modifying the Coordinator. The security layer protects both the farmer's data and the developer's API quota from adversarial misuse.

Agriculture accounts for the livelihoods of over 600 million people in India alone. Delivering reliable, conflict-resolved, multilingual advisory intelligence to this population — at zero marginal cost per query via open APIs and local SQLite fallbacks — represents a meaningful and sustainable contribution to food security and rural economic resilience.
