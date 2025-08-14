import os
import psycopg2
import sqlite3
from datetime import datetime, timedelta
from dotenv import load_dotenv
load_dotenv()

# # Update these credentials for your local PostgreSQL setup

# DB_NAME = os.getenv("DB_NAME")
# DB_USER = os.getenv("DB_USER")
# DB_PASSWORD = os.getenv("DB_PASSWORD")
# DB_HOST = os.("DB_HOST")
# DB_PORT = os.getengetenvv("DB_PORT")

# # Connect to PostgreSQL
# conn = psycopg2.connect(
#     dbname=DB_NAME,
#     user=DB_USER,
#     password=DB_PASSWORD,
#     host=DB_HOST,
#     port=DB_PORT
# )
conn = sqlite3.connect("secretary.sqlite3")

cur = conn.cursor()

# Create tables
cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    first TEXT,
    last TEXT,
    password TEXT,
    creds JSONB,
    is_google INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS events (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NOT NULL,
    length INTEGER
    description TEXT,
    location TEXT,
    type TEXT,
    super TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
""")

# Create index
cur.execute("""
CREATE INDEX IF NOT EXISTS idx_events_user_id ON events(user_id);
""")
cur.execute("""
CREATE UNIQUE INDEX idx_users_email ON users(email);         
""")

# Commit and clean up
conn.commit()
cur.close()
conn.close()

print("Tables created and sample data inserted.")
