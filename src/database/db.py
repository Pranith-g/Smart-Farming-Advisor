import sqlite3
import os

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DB_DIR, "farming.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_crop_by_name(name: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM crops WHERE name = ?", (name,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None

def list_all_crops():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM crops")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def recommend_crops_by_ph(ph: float):
    """
    Suggests crops whose ideal pH range accommodates the given pH value.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM crops 
        WHERE ideal_ph_min <= ? AND ideal_ph_max >= ?
    """, (ph, ph))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]
