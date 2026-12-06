
from flask import Flask, render_template, request, redirect, url_for, flash, Response
import sqlite3
import csv
import io
import os

app = Flask(__name__)
app.secret_key = "aquasense_secret_key"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "aquasense.db")

ALERT_THRESHOLD = 100


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def create_table():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS water_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reading_date TEXT NOT NULL,
            meter_reading REAL NOT NULL,
            consumption REAL
        )
    """)

    conn.commit()
    conn.close()


create_table()


@app.route("/")
def index():
    conn = get_db_connection()

    readings = conn.execute("""
        SELECT * FROM water_readings
        ORDER BY reading_date DESC, id DESC
    """).fetchall()

    total = conn.execute("""
        SELECT COALESCE(SUM(consumption), 0)
        FROM water_readings
    """).fetchone()[0]

    chart_rows = conn.execute("""
        SELECT reading_date, SUM(consumption) AS daily_consumption
        FROM water_readings
        WHERE consumption IS NOT NULL
        GROUP BY reading_date
        ORDER BY reading_date ASC
    """).fetchall()

    conn.close()

    chart_data = {
        "labels": [row["reading_date"] for row in chart_rows],
        "values": [row["daily_consumption"] for row in chart_rows]
    }

    alerts = [
        reading for reading in readings
        if reading["consumption"] is not None
        and reading["consumption"] > ALERT_THRESHOLD
    ]

    return render_template(
        "index.html",
        readings=readings,
        total=total,
        chart_data=chart_data,
        alerts=alerts,
        threshold=ALERT_THRESHOLD
    )


@app.route("/add", methods=["POST"])
def add_reading():
    reading_date = request.form.get("reading_date")
    meter_reading = request.form.get("meter_reading")

    try:
        meter_reading = float(meter_reading)

        if meter_reading < 0 or not reading_date:
            raise ValueError

    except (ValueError, TypeError):
        flash("Please enter a valid date and meter reading.")
        return redirect(url_for("index"))

    conn = get_db_connection()

    previous = conn.execute("""
        SELECT meter_reading, reading_date
        FROM water_readings
        ORDER BY reading_date DESC, id DESC
        LIMIT 1
    """).fetchone()

    consumption = None

    if previous:
        if reading_date < previous["reading_date"]:
            conn.close()
            flash("Reading date cannot be earlier than the previous reading.")
            return redirect(url_for("index"))

        consumption = meter_reading - previous["meter_reading"]

        if consumption < 0:
            conn.close()
            flash("New reading cannot be lower than the previous reading.")
            return redirect(url_for("index"))

    conn.execute("""
        INSERT INTO water_readings
        (reading_date, meter_reading, consumption)
        VALUES (?, ?, ?)
    """, (reading_date, meter_reading, consumption))

    conn.commit()
    conn.close()

    flash("Water reading saved successfully!")
    return redirect(url_for("index"))


@app.route("/delete/<int:reading_id>", methods=["POST"])
def delete_reading(reading_id):
    conn = get_db_connection()

    existing = conn.execute(
        "SELECT id FROM water_readings WHERE id = ?",
        (reading_id,)
    ).fetchone()

    if existing is None:
        conn.close()
        flash("Reading not found.")
        return redirect(url_for("index"))

    conn.execute(
        "DELETE FROM water_readings WHERE id = ?",
        (reading_id,)
    )

    # Recalculate consumption after deletion
    rows = conn.execute("""
        SELECT id, meter_reading
        FROM water_readings
        ORDER BY reading_date ASC, id ASC
    """).fetchall()

    previous_reading = None

    for row in rows:
        if previous_reading is None:
            consumption = None
        else:
            consumption = row["meter_reading"] - previous_reading

        conn.execute("""
            UPDATE water_readings
            SET consumption = ?
            WHERE id = ?
        """, (consumption, row["id"]))

        previous_reading = row["meter_reading"]

    conn.commit()
    conn.close()

    flash("Water reading deleted successfully!")
    return redirect(url_for("index"))


@app.route("/download-report")
def download_report():
    conn = get_db_connection()

    readings = conn.execute("""
        SELECT reading_date, meter_reading, consumption
        FROM water_readings
        ORDER BY reading_date ASC, id ASC
    """).fetchall()

    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Reading Date",
        "Meter Reading",
        "Consumption"
    ])

    for reading in readings:
        consumption = (
            reading["consumption"]
            if reading["consumption"] is not None
            else "Starting Reading"
        )

        writer.writerow([
            reading["reading_date"],
            reading["meter_reading"],
            consumption
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=AquaSense_Report.csv"
        }
    )


if __name__ == "__main__":
    app.run(debug=True)
