import sqlite3
from datetime import datetime, timedelta
from flask import g

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect("secretary.sqlite3")
        g.db.row_factory = sqlite3.Row
    return g.db

def addEvent(user_id, class_id, title, start_time, end_time, due_date, priority, description, location, type_):
    """
    Add a new event to the user's schedule.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO events (user_id, class_id, title, start_time, end_time, due_date, priority, description, location, type)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (
        user_id,
        class_id,
        title,
        start_time,
        end_time,
        due_date,
        priority,
        description,
        location,
        type_,
    ))
    conn.commit()

def update_event(event_id, user_id, title=None, description=None, start_time=None, end_time=None, due_date=None, priority=None, location=None, type_=None):
    """
    Update an existing event in the user's schedule.
    """
    conn = get_db()
    cur = conn.cursor()
    fields = []
    values = []
    if title:
        fields.append("title = ?")
        values.append(title)
    if description:
        fields.append("description = ?")
        values.append(description)
    if start_time:
        fields.append("start_time = ?")
        values.append(start_time)
    if end_time:
        fields.append("end_time = ?")
        values.append(end_time)
    if due_date:
        fields.append("due_date = ?")
        values.append(due_date)
    if location:
        fields.append("location = ?")
        values.append(location)
    if type_:
        fields.append("type = ?")
        values.append(type_)
    if priority:
        fields.append("priority = ?")
        values.append(priority)
    values.append(event_id)
    values.append(user_id)

    cur.execute(f"""
        UPDATE events
        SET {", ".join(fields)}
        WHERE id = ? AND user_id = ?;
    """, values)
    conn.commit()

def delete_event(event_id, user_id):
    """
    Delete an event from the user's schedule.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        DELETE FROM events
        WHERE id = ? AND user_id = ?;
    """, (event_id, user_id))
    conn.commit()

def get_events(user_id, start_time=None, end_time=None, type_=None):
    """
    Retrieve events for a user, optionally filtered by time range and type.
    """
    conn = get_db()
    cur = conn.cursor()
    query = "SELECT * FROM events WHERE user_id = ?"
    params = [user_id]
    if start_time:
        query += " AND start_time >= ?"
        params.append(start_time)
    if end_time:
        query += " AND end_time <= ?"
        params.append(end_time)
    if type_:
        query += " AND type = ?"
        params.append(type_)
    cur.execute(query, params)
    return [dict(row) for row in cur.fetchall()]

def find_free_time(user_id, start_date, end_date):
    """
    Find free time slots for a user between the given start_date and end_date.
    """
    conn = get_db()
    cur = conn.cursor()

    # Retrieve all events for the user within the specified date range
    cur.execute("""
        SELECT start_time, end_time
        FROM events
        WHERE user_id = ? AND start_time >= ? AND end_time <= ?
        ORDER BY start_time;
    """, (user_id, start_date, end_date))
    events = cur.fetchall()

    # Calculate free time slots
    free_slots = []
    current_time = datetime.fromisoformat(start_date)

    for event in events:
        event_start = datetime.fromisoformat(event["start_time"])
        if current_time < event_start:
            free_slots.append({"start_time": current_time.isoformat(), "end_time": event_start.isoformat()})
        current_time = max(current_time, datetime.fromisoformat(event["end_time"]))

    # Add remaining free time until the end_date
    end_time = datetime.fromisoformat(end_date)
    if current_time < end_time:
        free_slots.append({"start_time": current_time.isoformat(), "end_time": end_time.isoformat()})

    return free_slots
