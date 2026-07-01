import sqlite3
import os

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DB_DIR, "farming.db")

def init_db():
    os.makedirs(DB_DIR, exist_ok=True)
    
    # Connect and recreate the tables
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Drop existing tables if they exist to refresh schema
    cursor.execute("DROP TABLE IF EXISTS crops")
    cursor.execute("DROP TABLE IF EXISTS diseases")

    # Create crops table
    cursor.execute("""
    CREATE TABLE crops (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        ideal_ph_min REAL NOT NULL,
        ideal_ph_max REAL NOT NULL,
        water_requirement_daily_mm REAL NOT NULL,
        min_temp_c REAL NOT NULL,
        max_temp_c REAL NOT NULL,
        growth_stages TEXT NOT NULL
    )
    """)

    # Seed crops data: Rice, Wheat, Tomato, Maize, Potato, Beans, Pepper, Mango, Banana, Cotton
    crops_data = [
        ("Tomato", 6.0, 6.8, 5.0, 18.0, 30.0, "Seedling: 15 days, Vegetative: 25 days, Flowering: 20 days, Yield Formation: 20 days"),
        ("Maize", 5.8, 7.0, 6.0, 15.0, 32.0, "Establishment: 20 days, Vegetative: 40 days, Flowering: 30 days, Yield/Maturity: 30 days"),
        ("Wheat", 6.0, 7.0, 3.5, 10.0, 24.0, "Germination: 15 days, Tillering: 40 days, Flowering: 35 days, Maturity: 40 days"),
        ("Potato", 5.0, 6.0, 4.5, 12.0, 20.0, "Sprouting: 20 days, Vegetative: 35 days, Tuber Initiation: 15 days, Tuber Bulking: 30 days"),
        ("Rice", 5.5, 6.5, 10.0, 20.0, 35.0, "Nursery: 25 days, Vegetative: 55 days, Flowering: 30 days, Maturity: 40 days"),
        ("Beans", 6.0, 7.0, 4.0, 15.0, 27.0, "Germination: 10 days, Vegetative: 30 days, Flowering: 20 days, Maturity: 20 days"),
        ("Pepper", 6.0, 6.8, 4.5, 18.0, 30.0, "Establishment: 15 days, Vegetative: 30 days, Flowering: 25 days, Maturity: 25 days"),
        ("Mango", 5.5, 7.5, 3.0, 24.0, 36.0, "Vegetative growth: 60 days, Flowering/Fruiting: 90 days, Maturity: 30 days"),
        ("Banana", 5.5, 6.5, 7.0, 20.0, 32.0, "Vegetative phase: 120 days, Flowering: 60 days, Fruit development: 90 days"),
        ("Cotton", 5.8, 8.0, 5.0, 21.0, 35.0, "Germination: 10 days, Square formation: 30 days, Flowering: 40 days, Boll development: 40 days"),
    ]

    for crop in crops_data:
        cursor.execute("""
        INSERT OR REPLACE INTO crops (
            name, ideal_ph_min, ideal_ph_max, water_requirement_daily_mm, 
            min_temp_c, max_temp_c, growth_stages
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, crop)

    # Create diseases table with all required fields (immediate actions, treatments, prevention, irrigation, monitoring, professional help)
    cursor.execute("""
    CREATE TABLE diseases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        crop TEXT NOT NULL,
        name TEXT NOT NULL,
        name_kn TEXT,
        symptoms TEXT,
        symptoms_kn TEXT,
        causes TEXT,
        causes_kn TEXT,
        immediate_actions TEXT,
        immediate_actions_kn TEXT,
        treatment TEXT,
        treatment_kn TEXT,
        prevention TEXT,
        prevention_kn TEXT,
        irrigation_advice TEXT,
        irrigation_advice_kn TEXT,
        monitoring_advice TEXT,
        monitoring_advice_kn TEXT,
        professional_consultation TEXT,
        professional_consultation_kn TEXT
    )
    """)

    # Seed diseases data for: Tomato, Potato, Pepper, Rice, Mango, Banana, Cotton, Generic
    diseases_data = [
        # 1. Tomato Early Blight
        (
            "Tomato", "Early Blight", "ಅರ್ಲಿ ಬ್ಲೈಟ್ (ಆರಂಭಿಕ ಮಚ್ಚೆ ರೋಗ)",
            "Brown spots with concentric rings (target-like) on older leaves. Leaves yellow and drop.",
            "ಹಳೆಯ ಎಲೆಗಳ ಮೇಲೆ ಏಕಕೇಂದ್ರಕ ವಲಯಗಳನ್ನು ಹೊಂದಿರುವ ಕಂದು ಕಲೆಗಳು. ಎಲೆಗಳು ಹಳದಿಯಾಗಿ ಉದುರುತ್ತವೆ.",
            "Alternaria solani fungal pathogen, favored by warm, humid weather.",
            "ಆಲ್ಟರ್ನೇರಿಯಾ ಸೋಲಾನಿ ಶಿಲೀಂಧ್ರ ರೋಗಕಾರಕ, ಬೆಚ್ಚಗಿನ ಮತ್ತು ಆರ್ದ್ರ ಹವಾಮಾನದಿಂದ ಹರಡುತ್ತದೆ.",
            "Prune infected lower foliage to reduce splash dispersal.",
            "ಸೋಂಕು ಹರಡುವುದನ್ನು ತಡೆಯಲು ಕೆಳಗಿನ ಪೀಡಿತ ಎಲೆಗಳನ್ನು ಕತ್ತರಿಸಿ ತೆಗೆದುಹಾಕಿ.",
            "Apply copper-based or systemic organic fungicides.",
            "ತಾಮ್ರ ಆಧಾರಿತ ಅಥವಾ ವ್ಯವಸ್ಥಿತ ಸಾವಯವ ಶಿಲೀಂಧ್ರನಾಶಕಗಳನ್ನು ಬಳಸಿ.",
            "Plant resistant varieties, rotate crops, space plants for air circulation, avoid overhead watering.",
            "ರೋಗ ನಿರೋಧಕ ತಳಿಗಳನ್ನು ಬಳಸಿ, ಬೆಳೆ ಸರದಿ ಅನುಸರಿಸಿ, ಸೂಕ್ತ ಗಾಳಿಯಾಡುವಂತೆ ಅಂತರವಿಡಿ, ಮೇಲಿನಿಂದ ನೀರುಣಿಸುವುದನ್ನು ತಪ್ಪಿಸಿ.",
            "Maintain moderate watering; avoid keeping leaves wet. Water at the base.",
            "ಮಧ್ಯಮ ಪ್ರಮಾಣದಲ್ಲಿ ನೀರುಣಿಸಿ; ಎಲೆಗಳು ಒದ್ದೆಯಾಗದಂತೆ ನೋಡಿಕೊಳ್ಳಿ. ಗಿಡದ ಬೇರುಗಳಿಗೆ ನೀರು ಹಾಕಿ.",
            "Inspect lower leaves daily for early lesion development.",
            "ಆರಂಭಿಕ ಕಲೆಗಳ ಪತ್ತೆಗಾಗಿ ಪ್ರತಿದಿನ ಕೆಳಗಿನ ಎಲೆಗಳನ್ನು ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ.",
            "Consult local extension officer if blight spreads past 20% of crop.",
            "ರೋಗವು ಶೇ ೨೦ ಕ್ಕಿಂತ ಹೆಚ್ಚು ಹರಡಿದರೆ ಸ್ಥಳೀಯ ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 2. Tomato Healthy
        (
            "Tomato", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Leaf is green, firm, and free of spots, discoloration, or pests.",
            "ಎಲೆಯು ಹಸಿರಾಗಿದ್ದು, ಗಟ್ಟಿಯಾಗಿದೆ ಮತ್ತು ಯಾವುದೇ ಕಲೆಗಳು, ಬಣ್ಣ ಕಳೆದುಕೊಳ್ಳುವುದು ಅಥವಾ ಕೀಟಗಳಿಂದ ಮುಕ್ತವಾಗಿದೆ.",
            "Proper care, balanced watering, and good crop management.",
            "ಸರಿಯಾದ ಆರೈಕೆ, ಸಮತೋಲಿತ ನೀರುಣಿಸುವಿಕೆ ಮತ್ತು ಉತ್ತಮ ಬೆಳೆ ನಿರ್ವಹಣೆ.",
            "No immediate action required. Keep practicing good cultivation habits.",
            "ಯಾವುದೇ ತಕ್ಷಣದ ಕ್ರಮದ ಅಗತ್ಯವಿಲ್ಲ. ಉತ್ತಮ ಬೇಸಾಯ ಪದ್ಧತಿಗಳನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Maintain standard sanitation and healthy farming routines.",
            "ಪ್ರಮಾಣಿತ ನೈರ್ಮಲ್ಯ ಮತ್ತು ಆರೋಗ್ಯಕರ ಕೃಷಿ ಪದ್ಧತಿಗಳನ್ನು ಕಾಪಾಡಿಕೊಳ್ಳಿ.",
            "Continue standard watering schedule based on growth stages.",
            "ಬೆಳವಣಿಗೆಯ ಹಂತಗಳ ಆಧಾರದ ಮೇಲೆ ನಿಯಮಿತ ನೀರಾವರಿ ವೇಳಾಪಟ್ಟಿಯನ್ನು ಮುಂದುವರಿಸಿ.",
            "Inspect foliage twice a week for early signs of stress.",
            "ಯಾವುದೇ ಒತ್ತಡದ ಲಕ್ಷಣಗಳಿಗಾಗಿ ವಾರಕ್ಕೆ ಎರಡು ಬಾರಿ ಎಲೆಗಳನ್ನು ಪರೀಕ್ಷಿಸಿ.",
            "No consultation required. Keep in touch with local agronomist for routine soil check.",
            "ಯಾವುದೇ ತುರ್ತು ಸಂಪರ್ಕದ ಅಗತ್ಯವಿಲ್ಲ. ನಿಯಮಿತ ಮಣ್ಣಿನ ಪರೀಕ್ಷೆಗಾಗಿ ಸ್ಥಳೀಯ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಬಹುದು."
        ),
        # 3. Potato Late Blight
        (
            "Potato", "Late Blight", "ಲೇಟ್ ಬ್ಲೈಟ್ (ಅಂಗಮಾರಿ ರೋಗ)",
            "Dark, water-soaked spots on leaves with white mold on the underside in humid weather. Rapid leaf death.",
            "ಆರ್ದ್ರ ಹವಾಮಾನದಲ್ಲಿ ಬಿಳಿ ಅಚ್ಚು ಹೊಂದಿರುವ ಎಲೆಗಳ ಮೇಲೆ ಗಾಢವಾದ, ನೀರಿನಿಂದ ಒದ್ದೆಯಾದ ಕಲೆಗಳು. ಎಲೆಗಳ ತ್ವರಿತ ಸಾವು.",
            "Phytophthora infestans oomycete pathogen, spreads rapidly in cool, wet environments.",
            "ಫೈಟೊಫ್ಥೊರಾ ಇನ್ಫೆಸ್ಟನ್ಸ್ ರೋಗಕಾರಕ, ತಂಪಾದ ಮತ್ತು ಆರ್ದ್ರ ವಾತಾವರಣದಲ್ಲಿ ವೇಗವಾಗಿ ಹರಡುತ್ತದೆ.",
            "Destroy infected volunteer crops and cull piles immediately.",
            "ಪೀಡಿತ ಸ್ವಯಂಸೇವಕ ಬೆಳೆಗಳನ್ನು ಮತ್ತು ಕೊಳೆತ ಗೆಡ್ಡೆಗಳ ರಾಶಿಯನ್ನು ತಕ್ಷಣವೇ ನಾಶಮಾಡಿ.",
            "Apply preventative and curative systemic fungicides.",
            "ತಡೆಗಟ್ಟುವ ಮತ್ತು ಗುಣಪಡಿಸುವ ವ್ಯವಸ್ಥಿತ ಶಿಲೀಂಧ್ರನಾಶಕಗಳನ್ನು ಬಳಸಿ.",
            "Use certified disease-free seed tubers, avoid overhead irrigation, space rows properly.",
            "ಪ್ರಮಾಣೀಕೃತ ರೋಗ-ಮುಕ್ತ ಬಿತ್ತನೆ ಗೆಡ್ಡೆಗಳನ್ನು ಬಳಸಿ, ಓವರ್ ಹೆಡ್ ನೀರಾವರಿ ತಪ್ಪಿಸಿ, ಸಾಲುಗಳ ನಡುವೆ ಸೂಕ್ತ ಅಂತರವಿಡಿ.",
            "Ensure proper soil drainage; avoid waterlogging around tubers.",
            "ಮಣ್ಣಿನ ಉತ್ತಮ ಒಳಚರಂಡಿಯನ್ನು ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ; ಗೆಡ್ಡೆಗಳ ಸುತ್ತ ನೀರು ನಿಲ್ಲದಂತೆ ನೋಡಿಕೊಳ್ಳಿ.",
            "Monitor weather closely; damp conditions trigger late blight.",
            "ಹವಾಮಾನವನ್ನು ಸೂಕ್ಷ್ಮವಾಗಿ ಗಮನಿಸಿ; ಆರ್ದ್ರ ವಾತಾವರಣವು ರೋಗವನ್ನು ಪ್ರಚೋದಿಸುತ್ತದೆ.",
            "Contact local agricultural extension office immediately, as late blight can destroy whole fields in days.",
            "ತಕ್ಷಣ ಸ್ಥಳೀಯ ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ, ಈ ರೋಗವು ಕೆಲವೇ ದಿನಗಳಲ್ಲಿ ಇಡೀ ಜಮೀನನ್ನು ನಾಶಪಡಿಸಬಹುದು."
        ),
        # 4. Potato Healthy
        (
            "Potato", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Robust green foliage without spots or lesions. Stems are upright and healthy.",
            "ಯಾವುದೇ ಕಲೆಗಳು ಅಥವಾ ಹುಣ್ಣುಗಳಿಲ್ಲದ ಬಲವಾದ ಹಸಿರು ಎಲೆಗಳು. ಕಾಂಡಗಳು ನೆಟ್ಟಗೆ ಮತ್ತು ಆರೋಗ್ಯಕರವಾಗಿವೆ.",
            "Balanced nutrients, appropriate pH, and consistent moisture.",
            "ಸಮತೋಲಿತ ಪೋಷಕಾಂಶಗಳು, ಸೂಕ್ತವಾದ pH ಮತ್ತು ಸ್ಥಿರವಾದ ತೇವಾಂಶ.",
            "Continue current agronomy program.",
            "ಪ್ರಸ್ತುತ ಕೃಷಿ ಕಾರ್ಯಕ್ರಮವನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Keep potato patches clear of solanaceous weeds.",
            "ಆಲೂಗಡ್ಡೆ ಬೆಳೆಯ ಸುತ್ತಮುತ್ತಲಿನ ಕಳೆಗಳನ್ನು ತೆಗೆದುಹಾಕಿ.",
            "Maintain consistent soil moisture, especially during tuber formation.",
            "ಗೆಡ್ಡೆ ರಚನೆಯ ಸಮಯದಲ್ಲಿ ಮಣ್ಣಿನ ತೇವಾಂಶವನ್ನು ಸ್ಥಿರವಾಗಿ ಕಾಪಾಡಿಕೊಳ್ಳಿ.",
            "Inspect fields weekly.",
            "ವಾರಕ್ಕೊಮ್ಮೆ ಜಮೀನನ್ನು ಪರೀಕ್ಷಿಸಿ.",
            "Not needed for health issues. Consult agronomists for yield optimization.",
            "ಅಗತ್ಯವಿಲ್ಲ. ಇಳುವರಿ ಉತ್ತಮಗೊಳಿಸಲು ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಬಹುದು."
        ),
        # 5. Pepper Bacterial Spot
        (
            "Pepper", "Bacterial Spot", "ಬ್ಯಾಕ್ಟೀರಿಯಲ್ ಸ್ಪಾಟ್ (ಬ್ಯಾಕ್ಟೀರಿಯಾ ಮಚ್ಚೆ ರೋಗ)",
            "Small, dark, water-soaked spots on leaves. Leaf turning yellow and shedding.",
            "ಎಲೆಗಳ ಮೇಲೆ ಸಣ್ಣ, ಕಡು ಬಣ್ಣದ, ನೀರಿನಿಂದ ಒದ್ದೆಯಾದ ಕಲೆಗಳು. ಎಲೆ ಹಳದಿಯಾಗಿ ಉದುರುವುದು.",
            "Xanthomonas bacteria, carried via infected seed or water splashes.",
            "ಕ್ಸಾಂಥೋಮೊನಾಸ್ ಬ್ಯಾಕ್ಟೀರಿಯಾ, ಪೀಡಿತ ಬೀಜ ಅಥವಾ ನೀರಿನ ಹನಿಗಳ ಮೂಲಕ ಹರಡುತ್ತದೆ.",
            "Isolate and destroy infected plants or leaf litter to prevent spread.",
            "ಸೋಂಕು ಹರಡದಂತೆ ತಡೆಯಲು ಪೀಡಿತ ಸಸ್ಯಗಳನ್ನು ಅಥವಾ ಎಲೆಗಳನ್ನು ತೆಗೆದು ನಾಶಪಡಿಸಿ.",
            "Spray copper-based bactericides early in the morning.",
            "ಬೆಳಗ್ಗೆ ಬೇಗ ತಾಮ್ರ ಆಧಾರಿತ ಬ್ಯಾಕ್ಟೀರಿಯಾ ನಾಶಕಗಳನ್ನು ಸಿಂಪಡಿಸಿ.",
            "Use certified pathogen-free seeds, practice crop rotation, sanitize tools.",
            "ಪ್ರಮಾಣೀಕೃತ ರೋಗಮುಕ್ತ ಬೀಜಗಳನ್ನು ಬಳಸಿ, ಬೆಳೆ ಸರದಿ ಅನುಸರಿಸಿ, ಉಪಕರಣಗಳನ್ನು ಸ್ವಚ್ಛಗೊಳಿಸಿ.",
            "Water at the base using drip irrigation; wet leaves favor bacterial growth.",
            "ಹನಿ ನೀರಾವರಿ ಬಳಸಿ ಬೇರುಗಳಿಗೆ ನೀರುಣಿಸಿ; ಒದ್ದೆಯಾದ ಎಲೆಗಳು ಬ್ಯಾಕ್ಟೀರಿಯಾ ಬೆಳವಣಿಗೆಗೆ ಸಹಾಯ ಮಾಡುತ್ತವೆ.",
            "Check both sides of leaves daily for water-soaked spots.",
            "ನೀರಿನ ಕಲೆಗಳಿಗಾಗಿ ಪ್ರತಿದಿನ ಎಲೆಗಳ ಎರಡೂ ಬದಿಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
            "Consult agricultural experts if leaf drop exceeds 15%.",
            "ಎಲೆ ಉದುರುವಿಕೆ ಶೇ ೧೫ ಕ್ಕಿಂತ ಹೆಚ್ಚಾದರೆ ಕೃಷಿ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 6. Pepper Healthy
        (
            "Pepper", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Leaves are lush green, shiny, and free of physical or pathogen damages.",
            "ಎಲೆಗಳು ಹಸಿರಾಗಿದ್ದು, ಹೊಳೆಯುತ್ತಿವೆ ಮತ್ತು ಯಾವುದೇ ದೈಹಿಕ ಅಥವಾ ರೋಗಕಾರಕ ಹಾನಿಗಳಿಂದ ಮುಕ್ತವಾಗಿವೆ.",
            "Optimal growing temperatures and appropriate nitrogen levels.",
            "ಉತ್ತಮ ಬೆಳವಣಿಗೆ ತಾಪಮಾನ ಮತ್ತು ಸೂಕ್ತ ಸಾರಜನಕ ಮಟ್ಟ.",
            "Maintain current culture practices.",
            "ಪ್ರಸ್ತುತ ಕೃಷಿ ಪದ್ಧತಿಗಳನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Ensure regular crop spacing and clean irrigation source.",
            "ನಿಯಮಿತ ಬೆಳೆ ಅಂತರ ಮತ್ತು ಶುದ್ಧ ನೀರಾವರಿ ಮೂಲವನ್ನು ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ.",
            "Keep soil evenly moist, avoid water deficit.",
            "ಮಣ್ಣನ್ನು ಸಮವಾಗಿ ತೇವವಾಗಿಡಿ, ನೀರಿನ ಕೊರತೆಯನ್ನು ತಪ್ಪಿಸಿ.",
            "Inspect plants weekly for pests like aphids.",
            "ಕೀಟಗಳಿಗಾಗಿ ವಾರಕ್ಕೊಮ್ಮೆ ಸಸ್ಯಗಳನ್ನು ಪರೀಕ್ಷಿಸಿ.",
            "No action needed.",
            "ಯಾವುದೇ ಕ್ರಮದ ಅಗತ್ಯವಿಲ್ಲ."
        ),
        # 7. Rice Blast
        (
            "Rice", "Blast", "ಬ್ಲಾಸ್ಟ್ ರೋಗ (ಗಿಣ್ಣು ಒಣಗುವ ರೋಗ)",
            "Spindle-shaped spots on leaves with gray/white centers and brown borders. Nodal rot.",
            "ಬೂದು/ಬಿಳಿ ಮಧ್ಯಭಾಗ ಮತ್ತು ಕಂದು ಅಂಚುಗಳನ್ನು ಹೊಂದಿರುವ ಕಣ್ಣಿನ ಆಕಾರದ ಕಲೆಗಳು. ಗಿಣ್ಣು ಕೊಳೆಯುವುದು.",
            "Magnaporthe oryzae fungus, promoted by high humidity and warm nights.",
            "ಮ್ಯಾಗ್ನಾಪೋರ್ಥೆ ಒರೈಜಾ ಶಿಲೀಂಧ್ರ, ಹೆಚ್ಚಿನ ಆರ್ದ್ರತೆ ಮತ್ತು ಬೆಚ್ಚಗಿನ ರಾತ್ರಿಗಳಿಂದ ಹೆಚ್ಚಾಗುತ್ತದೆ.",
            "Avoid applying nitrogen fertilizers during active disease outbreak.",
            "ರೋಗ ಹರಡುವ ಸಮಯದಲ್ಲಿ ಸಾರಜನಕ ಗೊಬ್ಬರಗಳ ಬಳಕೆಯನ್ನು ತಪ್ಪಿಸಿ.",
            "Apply tricyclazole or copper fungicides if lesions spread on leaves.",
            "ಎಲೆಗಳ ಮೇಲೆ ಕಲೆಗಳು ಹರಡುತ್ತಿದ್ದರೆ ಟ್ರೈಸೈಕ್ಲಾಜೋಲ್ ಅಥವಾ ತಾಮ್ರದ ಶಿಲೀಂಧ್ರನಾಶಕಗಳನ್ನು ಬಳಸಿ.",
            "Plant resistant varieties, avoid overhead watering, manage crop density.",
            "ರೋಗ ನಿರೋಧಕ ತಳಿಗಳನ್ನು ಬಳಸಿ, ಎಲೆಗಳ ಮೇಲೆ ನೀರುಣಿಸುವುದನ್ನು ತಪ್ಪಿಸಿ, ಬೆಳೆ ಸಾಂದ್ರತೆಯನ್ನು ನಿಯಂತ್ರಿಸಿ.",
            "Keep field flooded in recommended levels to reduce plant susceptibility.",
            "ಸಸ್ಯದ ಸೂಕ್ಷ್ಮತೆಯನ್ನು ಕಡಿಮೆ ಮಾಡಲು ಶಿಫಾರಸು ಮಾಡಿದ ಮಟ್ಟದಲ್ಲಿ ಗದ್ದೆಯಲ್ಲಿ ನೀರು ನಿಲ್ಲಿಸಿ.",
            "Scout nursery and main field daily for spindle-shaped lesions.",
            "ಸಸಿ ಮಡಿ ಮತ್ತು ಮುಖ್ಯ ಗದ್ದೆಯಲ್ಲಿ ಪ್ರತಿದಿನ ಕಣ್ಣಿನ ಆಕಾರದ ಕಲೆಗಳನ್ನು ಪತ್ತೆಹಚ್ಚಿ.",
            "Consult local extension officer for chemical recommendations if blast infects crop nodes.",
            "ರೋಗವು ಗಿಣ್ಣಿಗೆ ತಗುಲಿದರೆ ರಾಸಾಯನಿಕ ಸಿಂಪಡಣೆಗಾಗಿ ತಕ್ಷಣ ಅಧಿಕಾರಿಗಳನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 8. Rice Healthy
        (
            "Rice", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Uniform light to dark green leaves, erect tillers, clean sheath.",
            "ಏಕರೂಪದ ತಿಳಿ ಅಥವಾ ಕಡು ಹಸಿರು ಎಲೆಗಳು, ನೆಟ್ಟಗಿನ ಸಸಿಗಳು, ಸ್ವಚ್ಛವಾದ ಕಾಂಡ.",
            "Optimal water levels and balanced fertilizer application.",
            "ಸೂಕ್ತ ನೀರಿನ ಮಟ್ಟ ಮತ್ತು ಸಮತೋಲಿತ ಗೊಬ್ಬರ ಅನ್ವಯ.",
            "Maintain flooded conditions according to crop stages.",
            "ಬೆಳೆಯ ಹಂತಗಳಿಗೆ ಅನುಗುಣವಾಗಿ ನೀರಿನ ಮಟ್ಟವನ್ನು ಕಾಪಾಡಿಕೊಳ್ಳಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Follow standard regional package of practices.",
            "ಪ್ರಮಾಣಿತ ಪ್ರಾದೇಶಿಕ ಕೃಷಿ ಪದ್ಧತಿಗಳನ್ನು ಅನುಸರಿಸಿ.",
            "Maintain recommended water level depending on growth stages.",
            "ಬೆಳವಣಿಗೆಯ ಹಂತಕ್ಕೆ ತಕ್ಕಂತೆ ಗದ್ದೆಯಲ್ಲಿ ನೀರಿನ ಮಟ್ಟವನ್ನು ಕಾಪಾಡಿಕೊಳ್ಳಿ.",
            "Monitor water quality and check for leaf folders weekly.",
            "ನೀರಿನ ಗುಣಮಟ್ಟವನ್ನು ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ ಮತ್ತು ವಾರಕ್ಕೊಮ್ಮೆ ಎಲೆ ಸುರುಳಿ ಹುಳು ಪತ್ತೆಹಚ್ಚಿ.",
            "No consultation required.",
            "ಯಾವುದೇ ಸಂಪರ್ಕದ ಅಗತ್ಯವಿಲ್ಲ."
        ),
        # 9. Mango Anthracnose
        (
            "Mango", "Anthracnose", "ಆಂಥ್ರಾಕ್ನೋಸ್ (ಕಪ್ಪು ಮಚ್ಚೆ ರೋಗ)",
            "Dark brown to black spots on leaves, flowers, and fruits. Leaf curling and drop.",
            "ಎಲೆಗಳು, ಹೂವುಗಳು ಮತ್ತು ಹಣ್ಣುಗಳ ಮೇಲೆ ಕಡು ಕಂದು ಅಥವಾ ಕಪ್ಪು ಕಲೆಗಳು. ಎಲೆ ಮುದುಡುವುದು ಮತ್ತು ಉದುರುವುದು.",
            "Colletotrichum gloeosporioides fungus, spread by wet weather.",
            "ಕೊಲೆಟೊಟ್ರಿಕಮ್ ಗ್ಲೋಯೋಸ್ಪೊರಿಯೊಯಿಡೆಸ್ ಶಿಲೀಂಧ್ರ, ಆರ್ದ್ರ ಹವಾಮಾನದಿಂದ ಹರಡುತ್ತದೆ.",
            "Prune infected twigs and burn them to eliminate inoculum.",
            "ಸೋಂಕಿನ ಮೂಲವನ್ನು ತೊಡೆದುಹಾಕಲು ಪೀಡಿತ ಕೊಂಬೆಗಳನ್ನು ಕತ್ತರಿಸಿ ಸುಟ್ಟುಹಾಕಿ.",
            "Spray copper oxychloride or carbendazim during leaf flush and flower production.",
            "ಎಲೆ ಚಿಗುರುವಾಗ ಮತ್ತು ಹೂ ಬಿಡುವ ಸಮಯದಲ್ಲಿ ತಾಮ್ರದ ಆಕ್ಸಿಕ್ಲೋರೈಡ್ ಅಥವಾ ಕಾರ್ಬೆಂಡಾಜಿಮ್ ಸಿಂಪಡಿಸಿ.",
            "Keep canopy open by regular pruning to allow wind penetration.",
            "ಗಾಳಿ ಚೆನ್ನಾಗಿ ಆಡಲು ನಿಯಮಿತವಾಗಿ ಮರಗಳನ್ನು ಕತ್ತರಿಸಿ ಮೇಲಾವರಣವನ್ನು ಮುಕ್ತವಾಗಿಡಿ.",
            "Avoid sprinkler irrigation; maintain base watering during dry spells.",
            "ಸ್ಪ್ರಿಂಕ್ಲರ್ ನೀರಾವರಿ ತಪ್ಪಿಸಿ; ಒಣ ಹವಾಮಾನದಲ್ಲಿ ಬುಡಕ್ಕೆ ಮಾತ್ರ ನೀರು ನೀಡಿ.",
            "Monitor tree canopy during wet spells and leaf flushes.",
            "ಆರ್ದ್ರ ವಾತಾವರಣ ಮತ್ತು ಹೊಸ ಚಿಗುರುಗಳು ಬರುವಾಗ ಮರದ ಮೇಲಾವರಣವನ್ನು ಮೇಲ್ವಿಚಾರಣೆ ಮಾಡಿ.",
            "Consult horticulture officer if young mango trees show twig dieback.",
            "ಚಿಕ್ಕ ಮಾವಿನ ಗಿಡಗಳ ಕೊಂಬೆಗಳು ಒಣಗುತ್ತಿದ್ದರೆ ತಕ್ಷಣ ತೋಟಗಾರಿಕಾ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 10. Mango Healthy
        (
            "Mango", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Shiny, glossy leaves. Clean bark and healthy flowering panicles.",
            "ಹೊಳೆಯುವ ಹಸಿರು ಎಲೆಗಳು. ಸ್ವಚ್ಛವಾದ ಮರದ ತೊಗಟೆ ಮತ್ತು ಆರೋಗ್ಯಕರ ಹೂಗೊಂಚಲುಗಳು.",
            "Healthy soil profile and appropriate seasonal pruning.",
            "ಆರೋಗ್ಯಕರ ಮಣ್ಣು ಮತ್ತು ಸೂಕ್ತ ಕಾಲೋಚಿತ ಸಮರುವಿಕೆ.",
            "Continue standard orchard management.",
            "ಪ್ರಮಾಣಿತ ತೋಟದ ನಿರ್ವಹಣೆಯನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Keep orchard ground free of fallen leaves and weeds.",
            "ತೋಟದ ನೆಲವನ್ನು ಉದುರಿದ ಎಲೆಗಳು ಮತ್ತು ಕಳೆಗಳಿಂದ ಮುಕ್ತವಾಗಿಡಿ.",
            "Irrigate mature trees during fruit development; reduce watering post-harvest.",
            "ಹಣ್ಣಿನ ಬೆಳವಣಿಗೆಯ ಸಮಯದಲ್ಲಿ ಮರಗಳಿಗೆ ನೀರುಣಿಸಿ; ಕೊಯ್ಲಿನ ನಂತರ ನೀರನ್ನು ಕಡಿಮೆ ಮಾಡಿ.",
            "Inspect orchard twice a month.",
            "ತಿಂಗಳಿಗೆ ಎರಡು ಬಾರಿ ತೋಟವನ್ನು ಪರೀಕ್ಷಿಸಿ.",
            "Consult extension service for pest control schedule before flowering.",
            "ಹೂಬಿಡುವ ಮೊದಲು ಕೀಟ ನಿಯಂತ್ರಣ ವೇಳಾಪಟ್ಟಿಗಾಗಿ ಕೃಷಿ ವಿಸ್ತರಣಾ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 11. Banana Sigatoka
        (
            "Banana", "Sigatoka", "ಸಿಗಟೋಕಾ ಎಲೆ ಚುಕ್ಕೆ ರೋಗ",
            "Pale yellow spots on leaves extending into dark streaks with dry gray centers.",
            "ಎಲೆಗಳ ಮೇಲೆ ತಿಳಿ ಹಳದಿ ಚುಕ್ಕೆಗಳು ಕಡು ಗೆರೆಗಳಾಗಿ ಹರಡಿ ಬೂದು ಒಣ ಕೇಂದ್ರಗಳನ್ನು ರೂಪಿಸುವುದು.",
            "Mycosphaerella fijiensis fungus, thrives in high rainfall and high humidity.",
            "ಮೈಕೋಸ್ಫರೆಲ್ಲಾ ಫಿಜಿಯೆನ್ಸಿಸ್ ಶಿಲೀಂಧ್ರ, ಹೆಚ್ಚಿನ ಮಳೆ ಮತ್ತು ತೇವಾಂಶದಲ್ಲಿ ಹರಡುತ್ತದೆ.",
            "De-leaf affected leaves showing advanced necrotic lesions immediately.",
            "ಸುಟ್ಟ ಗಾಯಗಳಂತಹ ಲಕ್ಷಣಗಳನ್ನು ತೋರಿಸುವ ಎಲೆಗಳನ್ನು ತಕ್ಷಣ ಕತ್ತರಿಸಿ ತೆಗೆದುಹಾಕಿ.",
            "Apply systemic triazole fungicides mixed with mineral oil.",
            "ಖನಿಜ ತೈಲದೊಂದಿಗೆ ಬೆರೆಸಿದ ವ್ಯವಸ್ಥಿತ ಟ್ರೈಸೈಕ್ಲಾಜೋಲ್ ಶಿಲೀಂಧ್ರನಾಶಕಗಳನ್ನು ಬಳಸಿ.",
            "Ensure proper drainage, control weeds to reduce field humidity, space plants properly.",
            "ಉತ್ತಮ ಒಳಚರಂಡಿ ಒದಗಿಸಿ, ಜಮೀನಿನಲ್ಲಿ ತೇವಾಂಶ ಕಡಿಮೆ ಮಾಡಲು ಕಳೆ ನಿಯಂತ್ರಿಸಿ, ಸೂಕ್ತ ಅಂತರವಿಡಿ.",
            "Ensure field does not accumulate standing water; bananas need moist but not waterlogged soil.",
            "ಜಮೀನಿನಲ್ಲಿ ನೀರು ನಿಲ್ಲದಂತೆ ನೋಡಿಕೊಳ್ಳಿ; ಬಾಳೆಗೆ ತೇವವಾದ ಆದರೆ ಜೌಗು ಇಲ್ಲದ ಮಣ್ಣು ಬೇಕು.",
            "Check the youngest leaves weekly for yellow spots or streaks.",
            "ಹೊಸ ಎಲೆಗಳಲ್ಲಿ ಹಳದಿ ಚುಕ್ಕೆಗಳು ಅಥವಾ ಗೆರೆಗಳಿಗಾಗಿ ವಾರಕ್ಕೊಮ್ಮೆ ಪರಿಶೀಲಿಸಿ.",
            "Seek guidance from agricultural department if infection reaches the upper canopy.",
            "ಸೋಂಕು ಮೇಲಿನ ಎಲೆಗಳಿಗೆ ತಲುಪಿದರೆ ಕೃಷಿ ಇಲಾಖೆಯಿಂದ ಮಾರ್ಗದರ್ಶನ ಪಡೆಯಿರಿ."
        ),
        # 12. Banana Healthy
        (
            "Banana", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Large, broad green leaves with no spot lesions or tears. Healthy pseudostem.",
            "ಯಾವುದೇ ಕಲೆಗಳು ಅಥವಾ ಹರಿದ ಭಾಗಗಳಿಲ್ಲದ ದೊಡ್ಡ, ಅಗಲವಾದ ಹಸಿರು ಎಲೆಗಳು. ಬಲವಾದ ಕಾಂಡ.",
            "Good organic matter in soil, warm temperature and humid conditions.",
            "ಮಣ್ಣಿನಲ್ಲಿ ಉತ್ತಮ ಸಾವಯವ ಪದಾರ್ಥಗಳು, ಬೆಚ್ಚಗಿನ ತಾಪಮಾನ ಮತ್ತು ಆರ್ದ್ರ ವಾತಾವರಣ.",
            "Continue fertilizing with potassium-rich fertilizers.",
            "ಪೊಟ್ಯಾಸಿಯಮ್ ಸಮೃದ್ಧವಾಗಿರುವ ಗೊಬ್ಬರಗಳನ್ನು ನೀಡುವುದನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Apply adequate mulch around the pseudostem base.",
            "ಕಾಂಡದ ಬುಡದ ಸುತ್ತಲೂ ಸಾಕಷ್ಟು ಹೊದಿಕೆಯನ್ನು ಒದಗಿಸಿ.",
            "Provide regular heavy watering; bananas have high water requirement.",
            "ನಿಯಮಿತವಾಗಿ ಸಾಕಷ್ಟು ನೀರುಣಿಸಿ; ಬಾಳೆ ಬೆಳೆಗೆ ಹೆಚ್ಚಿನ ನೀರಿನ ಅವಶ್ಯಕತೆ ಇರುತ್ತದೆ.",
            "Monitor plant stability and check for weevil borers monthly.",
            "ಸಸ್ಯದ ಸ್ಥಿರತೆಯನ್ನು ಗಮನಿಸಿ ಮತ್ತು ತಿಂಗಳಿಗೊಮ್ಮೆ ಕಾಂಡ ಕೊರೆಯುವ ಹುಳು ಪತ್ತೆಹಚ್ಚಿ.",
            "Consult specialist for bunch management post flowering.",
            "ಹೂ ಬಿಟ್ಟ ನಂತರ ಗೊನೆಗಳ ನಿರ್ವಹಣೆಗಾಗಿ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 13. Cotton Bacterial Blight
        (
            "Cotton", "Bacterial Blight", "ಬ್ಯಾಕ್ಟೀರಿಯಲ್ ಬ್ಲೈಟ್ (ಬ್ಯಾಕ್ಟೀರಿಯಾ ಅಂಗಮಾರಿ)",
            "Angular leaf spots, red-brown spots on bolls, black spots on stems.",
            "ಕೋನೀಯ ಎಲೆ ಕಲೆಗಳು, ಕಾಯಿಗಳ ಮೇಲೆ ಕೆಂಪು-ಕಂದು ಕಲೆಗಳು, ಕಾಂಡಗಳ ಮೇಲೆ ಕಪ್ಪು ಕಲೆಗಳು.",
            "Xanthomonas citri subsp. malvacearum bacterium, spread by splash and wind.",
            "ಕ್ಸಾಂಥೋಮೊನಾಸ್ ಸಿಟ್ರಿ ಸಬ್‌ಸ್ಪೀಷೀಸ್ ಮಾಲ್ವೇಸಿಯಾರಮ್ ಬ್ಯಾಕ್ಟೀರಿಯಾ, ಹನಿ ಮತ್ತು ಗಾಳಿಯಿಂದ ಹರಡುತ್ತದೆ.",
            "Remove and destroy infected plant debris after harvest.",
            "ಕೊಯ್ಲಿನ ನಂತರ ಪೀಡಿತ ಸಸ್ಯದ ಅವಶೇಷಗಳನ್ನು ತೆಗೆದು ನಾಶಪಡಿಸಿ.",
            "Apply copper sulfate or streptomycin bactericide spray.",
            "ತಾಮ್ರದ ಸಲ್ಫೇಟ್ ಅಥವಾ ಸ್ಟ್ರೆಪ್ಟೊಮೈಸಿನ್ ಬ್ಯಾಕ್ಟೀರಿಯಾ ನಾಶಕವನ್ನು ಸಿಂಪಡಿಸಿ.",
            "Use acid-delinted certified seed, plant resistant cultivars, clean equipment.",
            "ಆಮ್ಲ-ಸಂಸ್ಕರಿಸಿದ ಪ್ರಮಾಣೀಕೃತ ಬೀಜಗಳನ್ನು ಬಳಸಿ, ರೋಗ ನಿರೋಧಕ ತಳಿಗಳನ್ನು ಬೆಳೆಸಿ, ಉಪಕರಣಗಳನ್ನು ಸ್ವಚ್ಛಗೊಳಿಸಿ.",
            "Avoid overhead irrigation; wet canopy promotes disease transmission.",
            "ಓವರ್ ಹೆಡ್ ನೀರಾವರಿ ತಪ್ಪಿಸಿ; ಒದ್ದೆಯಾದ ಮೇಲಾವರಣವು ರೋಗ ಹರಡುವಿಕೆಯನ್ನು ಉತ್ತೇಜಿಸುತ್ತದೆ.",
            "Scout crop weekly during vegetative growth for angular water-soaked lesions.",
            "ಬೆಳವಣಿಗೆಯ ಹಂತದಲ್ಲಿ ಕೋನೀಯ ನೀರಿನ ಕಲೆಗಳಿಗಾಗಿ ವಾರಕ್ಕೊಮ್ಮೆ ಬೆಳೆಯನ್ನು ಪರೀಕ್ಷಿಸಿ.",
            "Consult cotton expert if symptoms occur on young squares or bolls.",
            "ಹೂಮೊಗ್ಗುಗಳು ಅಥವಾ ಕಾಯಿಗಳ ಮೇಲೆ ಲಕ್ಷಣಗಳು ಕಂಡುಬಂದರೆ ತಕ್ಷಣ ಹತ್ತಿ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 14. Cotton Healthy
        (
            "Cotton", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Bright green leaves, clean white squares, and sturdy growing tips.",
            "ಪ್ರಕಾಶಮಾನವಾದ ಹಸಿರು ಎಲೆಗಳು, ಸ್ವಚ್ಛವಾದ ಬಿಳಿ ಹೂಮೊಗ್ಗುಗಳು ಮತ್ತು ಗಟ್ಟಿಮುಟ್ಟಾದ ಚಿಗುರುಗಳು.",
            "Optimal warm temperature and balanced NPK fertilizer.",
            "ಸೂಕ್ತ ಬೆಚ್ಚಗಿನ ತಾಪಮಾನ ಮತ್ತು ಸಮತೋಲಿತ ಎನ್‌ಪಿಕೆ ಗೊಬ್ಬರ.",
            "Continue balanced fertilization.",
            "ಸಮತೋಲಿತ ರಸಗೊಬ್ಬರ ನೀಡಿಕೆಯನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Control early sucking pests to maintain health.",
            "ಆರೋಗ್ಯ ಕಾಪಾಡಿಕೊಳ್ಳಲು ಆರಂಭಿಕ ರಸ ಹೀರುವ ಕೀಟಗಳನ್ನು ನಿಯಂತ್ರಿಸಿ.",
            "Water deeply but infrequently; cotton has deep roots.",
            "ಆಳವಾಗಿ ಆದರೆ ಕಡಿಮೆ ಬಾರಿ ನೀರುಣಿಸಿ; ಹತ್ತಿ ಆಳವಾದ ಬೇರುಗಳನ್ನು ಹೊಂದಿರುತ್ತದೆ.",
            "Inspect cotton bolls weekly for pest infestation.",
            "ಕೀಟಗಳ ಬಾಧೆಗಾಗಿ ವಾರಕ್ಕೊಮ್ಮೆ ಹತ್ತಿ ಕಾಯಿಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
            "Consult extension officer for pest control schedule before square formation.",
            "ಮೊಗ್ಗು ಬಿಡುವ ಮೊದಲು ಕೀಟ ನಿಯಂತ್ರಣ ವೇಳಾಪಟ್ಟಿಗಾಗಿ ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 15. Generic Fungal Spot
        (
            "Generic", "Fungal Spot", "ಶಿಲೀಂಧ್ರ ಮಚ್ಚೆ ರೋಗ",
            "Circular brown or black spots on leaves, dry leaf margins, powdery growth.",
            "ಎಲೆಗಳ ಮೇಲೆ ವೃತ್ತಾಕಾರದ ಕಂದು ಅಥವಾ ಕಪ್ಪು ಕಲೆಗಳು, ಒಣಗಿದ ಎಲೆಯ ಅಂಚುಗಳು, ಪುಡಿಯಂತಹ ಬೆಳವಣಿಗೆ.",
            "Various fungal spores (Cercospora, Septoria, etc.) active in moist air.",
            "ವಿವಿಧ ಶಿಲೀಂಧ್ರ ಬೀಜಕಗಳು (ಸೆರ್ಕೋಸ್ಪೊರಾ, ಸೆಪ್ಟೋರಿಯಾ ಇತ್ಯಾದಿ) ಆರ್ದ್ರ ಗಾಳಿಯಲ್ಲಿ ಸಕ್ರಿಯವಾಗಿರುತ್ತವೆ.",
            "Prune infected parts and avoid watering at night.",
            "ಪೀಡಿತ ಭಾಗಗಳನ್ನು ಕತ್ತರಿಸಿ ಮತ್ತು ರಾತ್ರಿ ಸಮಯದಲ್ಲಿ ನೀರುಣಿಸುವುದನ್ನು ತಪ್ಪಿಸಿ.",
            "Apply broad-spectrum organic or copper fungicide.",
            "ವ್ಯಾಪಕ ಶ್ರೇಣಿಯ ಸಾವಯವ ಅಥವಾ ತಾಮ್ರದ ಶಿಲೀಂಧ್ರನಾಶಕವನ್ನು ಬಳಸಿ.",
            "Remove weeds, space plants properly, sanitize garden tools.",
            "ಕಳೆಗಳನ್ನು ತೆಗೆದುಹಾಕಿ, ಸಸ್ಯಗಳ ನಡುವೆ ಸರಿಯಾದ ಅಂತರವಿಡಿ, ತೋಟದ ಉಪಕರಣಗಳನ್ನು ಸ್ವಚ್ಛಗೊಳಿಸಿ.",
            "Maintain base watering; dry leaves prevent spore germination.",
            "ಬೇರುಗಳಿಗೆ ನೀರು ಹಾಕಿ; ಒಣ ಎಲೆಗಳು ಶಿಲೀಂಧ್ರ ಹರಡುವುದನ್ನು ತಡೆಯುತ್ತವೆ.",
            "Check leaves weekly for yellowing halos or tiny black spots.",
            "ಹಳದಿ ವಲಯಗಳು ಅಥವಾ ಸಣ್ಣ ಕಪ್ಪು ಚುಕ್ಕೆಗಳಿಗಾಗಿ ವಾರಕ್ಕೊಮ್ಮೆ ಎಲೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
            "Consult local nursery or agricultural expert if spots cover large foliage area.",
            "ಚುಕ್ಕೆಗಳು ಹೆಚ್ಚಿನ ಎಲೆಗಳನ್ನು ಆವರಿಸಿದರೆ ಸ್ಥಳೀಯ ಸಸ್ಯೋದ್ಯಾನ ಅಥವಾ ಕೃಷಿ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        ),
        # 16. Generic Healthy
        (
            "Generic", "Healthy", "ಆರೋಗ್ಯಕರ",
            "Leaves show standard green color, firm structure, normal growth.",
            "ಎಲೆಗಳು ಸಾಮಾನ್ಯ ಹಸಿರು ಬಣ್ಣ, ಗಟ್ಟಿಮುಟ್ಟಾದ ರಚನೆ ಮತ್ತು ಸಹಜ ಬೆಳವಣಿಗೆಯನ್ನು ತೋರಿಸುತ್ತವೆ.",
            "Balanced soil nutrients, suitable pH and water.",
            "ಸಮತೋಲಿತ ಮಣ್ಣಿನ ಪೋಷಕಾಂಶಗಳು, ಸೂಕ್ತವಾದ pH ಮತ್ತು ನೀರು.",
            "Maintain current cultivation routines.",
            "ಪ್ರಸ್ತುತ ಬೇಸಾಯ ಪದ್ಧತಿಯನ್ನು ಮುಂದುವರಿಸಿ.",
            "None required.",
            "ಯಾವುದೇ ಚಿಕಿತ್ಸೆ ಅಗತ್ಯವಿಲ್ಲ.",
            "Perform soil testing annually and clean weeding.",
            "ವಾರ್ಷಿಕವಾಗಿ ಮಣ್ಣಿನ ಪರೀಕ್ಷೆ ನಡೆಸಿ ಮತ್ತು ಕಳೆ ನಿಯಂತ್ರಿಸಿ.",
            "Water regularly based on soil feel method (water when top 1 inch is dry).",
            "ಮಣ್ಣಿನ ತೇವಾಂಶದ ಆಧಾರದ ಮೇಲೆ ನೀರುಣಿಸಿ (ಮೇಲಿನ ೧ ಇಂಚು ಮಣ್ಣು ಒಣಗಿದಾಗ ನೀರು ಹಾಕಿ).",
            "Monitor plant health twice a month.",
            "ತಿಂಗಳಿಗೆ ಎರಡು ಬಾರಿ ಸಸ್ಯದ ಆರೋಗ್ಯವನ್ನು ಪರೀಕ್ಷಿಸಿ.",
            "Consult specialists for general growth improvements.",
            "ಸಾಮಾನ್ಯ ಬೆಳವಣಿಗೆ ಸುಧಾರಣೆಗಳಿಗಾಗಿ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
        )
    ]

    for disease in diseases_data:
        cursor.execute("""
        INSERT OR REPLACE INTO diseases (
            crop, name, name_kn, symptoms, symptoms_kn, 
            causes, causes_kn, immediate_actions, immediate_actions_kn,
            treatment, treatment_kn, prevention, prevention_kn,
            irrigation_advice, irrigation_advice_kn,
            monitoring_advice, monitoring_advice_kn,
            professional_consultation, professional_consultation_kn
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, disease)

    conn.commit()
    conn.close()
    print(f"Database initialized and seeded with crops and diseases at {DB_PATH}")

if __name__ == "__main__":
    init_db()
