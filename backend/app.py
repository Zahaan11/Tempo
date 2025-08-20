import os
import sqlite3
import json
from flask import Flask, jsonify, redirect, request, session
from flask_cors import CORS
from dotenv import load_dotenv
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from datetime import datetime, timedelta
from openai import OpenAI
from datetime import datetime
import pytz
from flask import g
import bcrypt
from schedule import *

client = OpenAI(api_key = os.getenv("OPEN_AI_KEY"))

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

# CORS: allow frontend & support cookies
CORS(app, origins=["http://localhost:3000"], supports_credentials=True)

os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/classroom",
    "https://www.googleapis.com/auth/gmail",
    "https://www.googleapis.com/auth/calendar"
]

@app.errorhandler(Exception)
def handle_exception(e):
    """Global error handler."""
    return jsonify({"error": str(e)}), 500

def get_db():
    try:
        if "db" not in g:
            g.db = sqlite3.connect("secretary.sqlite3")
            g.db.row_factory = sqlite3.Row
        return g.db
    except Exception as e:
        raise Exception(f"Database connection error: {str(e)}")

@app.teardown_appcontext
def close_db(exception):
    try:
        db = g.pop("db", None)
        if db is not None:
            db.close()
    except Exception as e:
        print(f"Error closing database: {str(e)}")

def addUser(email, first, last, password=None, creds=None):
    conn = get_db()
    cur = conn.cursor()

    if creds:  # Google login
        cur.execute("""
            INSERT INTO users (email, first, last, creds, is_google)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(email) DO UPDATE SET creds=excluded.creds
        """, (email, first, last, json.dumps(creds)))
    else:  # Password login
        cur.execute("""
            INSERT INTO users (email, first, last, password, is_google)
            VALUES (?, ?, ?, ?, 0)
            ON CONFLICT(email) DO NOTHING
        """, (email, first, last, password))

    conn.commit()

    cur.execute("SELECT id FROM users WHERE email = ?", (email,))
    row = cur.fetchone()
    return row["id"] if row else None

@app.route("/api/logout")
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})

def get_flow(state=None):
    return Flow.from_client_config(
        {
            "web": {
                "client_id": os.getenv("GOOGLE_CLIENT_ID"),
                "client_secret": os.getenv("GOOGLE_CLIENT_SECRET"),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost:5000/api/oauth2callback"]
            }
        },
        scopes=SCOPES,
        state=state,
        redirect_uri="http://localhost:5000/api/oauth2callback"
    )

@app.route("/api/signup", methods=["POST"])
def signup():
    try:
        conn = get_db()
        cur = conn.cursor()

        data = request.json
        email = data["email"]
        password = data["password"]
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')  # Hash password
        first = data.get("first")
        last = data.get("last")

        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        if cur.fetchone():
            return jsonify({"error": "User already exists"}), 400

        cur.execute("""
            INSERT INTO users (email, first, last, password, is_google)
            VALUES (?, ?, ?, ?, 0);
        """, (email, first, last, hashed_password))  # Store hashed password
        conn.commit()

        return jsonify({"message": "Signup successful"})
    except Exception as e:
        return jsonify({"error": f"Signup failed: {str(e)}"}), 500

@app.route("/api/login", methods=["POST"])
def login():
    try:
        conn = get_db()
        cur = conn.cursor()

        data = request.json
        email = data["email"]
        password = data["password"]

        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = cur.fetchone()

        if not user or user["is_google"]:
            return jsonify({"error": "Use Google login"}), 400

        if not bcrypt.checkpw(password.encode('utf-8'), user["password"].encode('utf-8')):  # Verify hashed password
            return jsonify({"error": "Invalid credentials"}), 401

        # set session or return JWT
        session["user_id"] = user["id"]
        return jsonify({"message": "Logged in"})

    except Exception as e:
        return jsonify({"error": f"Login failed: {str(e)}"}), 500




def addDeadline(user_id, title, desc, time, loc, super_="self"):

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    INSERT INTO events (user_id, title, start_time, end_time, length, description, location, type, super)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
    """, (
        user_id,
        title,
        time,
        time,
        0,
        desc,
        loc,
        "deadline",
        super_
    ))

def updateFree(desc, user_id, timezone):
    try:
        conn = get_db()
        cur = conn.cursor()

        tz = pytz.timezone(timezone)
        cur.execute("""
            SELECT *
            FROM events
            WHERE user_id = %s AND type = 'free';
        """, (user_id,))
        frees = cur.fetchall()
        dict_frees = [dict(free) for free in frees]
        json_frees = json.dumps(dict_frees)

        prompt = f"""
        You are a helpful assistant. Update the following json array of free time based on the user description.
        You can add and remove events, and if you need to modify one, you should instead delete the original and make a new one 
        You should return a json two item list - PLEASE MAKE SURE THE OUTPUT WILL BE ACCEPTED BY json.loads in python
        The first item should be a list of the id's of existing event objects that need to be deleted - THIS IS NOT THE SAME AS THE USER_ID
        The second item should be a list of dictionarys representing new event objects that need to be created
        Each event should have: title (THIS SHOULD ALWAYS BE "Free"), description (THIS SHOULD ALWAYS BE "User is free"), start_time (ISO format), end_time (ISO format), type (THIS SHOULD ALWAYS BE "free").
        You should determine the start and end time of each event based on the user's description of their free time
        The current JSON will have more fields than the dictionaries you create, BUT YOU DO NOT NEED TO ADD ANY FIELDS BESIDES THE ONES SPECIFIED ABOVE TO YOUR DICTIONARIES
        Today's date is {datetime.now().strftime('%Y-%m-%d')}.
        Users timezone: {timezone}

        Example output where the user's timezone is Eastern Standard Time:
        [
            [
                213,
                5126,
                432,
                1,
                98
            ],
            [
                {
                    "title": "Free",
                    "description": "User is free",
                    "start_time": "2025-07-02T14:00:00-04:00",
                    "end_time": "2025-07-02T17:00:00-04:00",
                    "type": "free"
                },
                {
                    "title": "Free",
                    "description": "User is free",
                    "start_time": "2025-08-02T12:00:00-04:00",
                    "end_time": "2025-08-02T14:00:00-04:00",
                    "type": "free"
                }
            ]
        ]

        Current JSON: {json_frees}
        Description: {desc}
        """

        response = client.chat.completions.create(
            model="gpt-4o",  # Use whichever model you have access to
            messages=[{"role": "user", "content": prompt}]
        )

        text_response = response.choices[0].message.content

        try:
            output = json.loads(text_response)
            for id in output[0]:
                cur.execute("DELETE FROM events WHERE id = ?", (id,))
            for event in output[1]:
                event["user_id"] = user_id
                addEvent(
                    user_id,
                    event["title"],
                    event["description"],
                    datetime.fromisoformat(event["start_time"]),
                    int((datetime.fromisoformat(event["end_time"]) - datetime.fromisoformat(event["start_time"])).total_seconds() / 60),
                    "",  # location is optional
                    event["type"]
                )

        except Exception as e:
            raise Exception(f"Failed to parse AI response: {str(e)}")

    except Exception as e:
        raise Exception(f"Update free time failed: {str(e)}")

@app.route("/api/update-schedule", methods=["POST"])
def update_schedule():
    try:
        data = request.get_json()
        user_id = data.get("user_id")
        description = data.get("description")
        timezone = data.get("timezone")

        updateSchedule(description, user_id, timezone)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"error": f"Update schedule failed: {str(e)}"}), 500

def updateSchedule(desc, user_id, timezone):
    try:
        conn = get_db()
        cur = conn.cursor()

        tz = pytz.timezone(timezone)
        cur.execute("""
            SELECT *
            FROM events
            WHERE user_id = ?;
        """, (user_id,))
        events = cur.fetchall()
        dict_events = [dict(event) for event in events]
        json_events = json.dumps(dict_events)

        prompt = f"""
        You are a helpful assistant. Update the following JSON array of events based on the user description.
        You can add, remove, or modify events. If you modify an event, delete the original and create a new one.
        Return a JSON two-item list:
        1. A list of IDs of existing event objects to delete.
        2. A list of dictionaries representing new event objects to create.
        Each event should have: title, description, start_time (ISO format), end_time (ISO format), type.
        Today's date is {datetime.now().strftime('%Y-%m-%d')}.
        User's timezone: {timezone}

        Current JSON: {json_events}
        Description: {desc}
        """

        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}]
        )

        text_response = response.choices[0].message.content

        try:
            output = json.loads(text_response)
            for id in output[0]:
                cur.execute("DELETE FROM events WHERE id = ?", (id,))
            for event in output[1]:
                event["user_id"] = user_id
                addEvent(
                    user_id,
                    event["title"],
                    event["description"],
                    datetime.fromisoformat(event["start_time"]),
                    int((datetime.fromisoformat(event["end_time"]) - datetime.fromisoformat(event["start_time"])).total_seconds() / 60),
                    "",  # location is optional
                    event["type"]
                )
        except Exception as e:
            raise Exception(f"Failed to parse AI response: {str(e)}")

    except Exception as e:
        raise Exception(f"Update schedule failed: {str(e)}")

@app.route("/api/login-url")
def login_url():
    flow = get_flow()
    auth_url, state = flow.authorization_url(
        prompt="consent",
        access_type="offline",
        include_granted_scopes="true"
    )
    session["state"] = state
    return jsonify({"url": auth_url})

@app.route("/api/oauth2callback")
def oauth2callback():
    state = session.get("state")
    if not state:
        return jsonify({"error": "Missing state"}), 400

    flow = get_flow(state=state)
    flow.fetch_token(authorization_response=request.url)
    creds = flow.credentials

    service = build("oauth2", "v2", credentials=creds)
    userinfo = service.userinfo().get().execute()

    email = userinfo["email"]
    first = userinfo.get("given_name", "")
    last = userinfo.get("family_name", "")

    user_id = addUser(
        email=email,
        first=first,
        last=last,
        creds={
            "token": creds.token,
            "refresh_token": creds.refresh_token,
            "token_uri": creds.token_uri,
            "client_id": creds.client_id,
            "client_secret": creds.client_secret,
            "scopes": creds.scopes
        }
    )

    session["user_id"] = user_id
    session["email"] = email

    return redirect("/dashboard.html")

@app.route("/api/courses")
def get_courses():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT google_creds FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()

    if not row or not row["google_creds"]:
        return jsonify({"error": "No Google credentials found"}), 401

    creds_dict = json.loads(row["google_creds"])
    creds = Credentials(**creds_dict)

    service = build("classroom", "v1", credentials=creds)
    results = service.courses().list(pageSize=20).execute()
    courses = results.get("courses", [])

    return jsonify(courses)


if __name__ == "__main__":
    app.run(port=5000, debug=True)