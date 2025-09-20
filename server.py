from flask import Flask, request, jsonify, send_file, render_template
import sqlite3
import os
from fpdf import FPDF
from datetime import datetime

app = Flask(__name__)

# Use absolute path for database
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bus_system.db")

# --- Helper Functions ---
def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    # Requests table
    cur.execute('''CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pickup_location TEXT,
                    dropoff_location TEXT,
                    passengers INTEGER,
                    pickup_date TEXT,
                    pickup_time TEXT,
                    employee TEXT,
                    status TEXT DEFAULT 'Active',
                    created_at TEXT DEFAULT (datetime('now','localtime'))
                )''')

    # Buses table
    cur.execute('''CREATE TABLE IF NOT EXISTS buses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id INTEGER,
                    bus_type TEXT,
                    quantity INTEGER,
                    plate_number TEXT,
                    driver_name TEXT,
                    driver_phone TEXT,
                    FOREIGN KEY(request_id) REFERENCES requests(id)
                )''')

    # Route costs table
    cur.execute('''CREATE TABLE IF NOT EXISTS route_costs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pickup_location TEXT,
                    dropoff_location TEXT,
                    bus_type TEXT,
                    cost_per_bus INTEGER,
                    route_budget INTEGER
                )''')

    # History table
    cur.execute('''CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id INTEGER,
                    pickup_location TEXT,
                    dropoff_location TEXT,
                    passengers INTEGER,
                    pickup_date TEXT,
                    pickup_time TEXT,
                    employee TEXT,
                    status TEXT,
                    action TEXT,
                    action_date TEXT
                )''')

    # Default routes - only insert if table is empty
    cur.execute("SELECT COUNT(*) FROM route_costs")
    if cur.fetchone()[0] == 0:
        locations = [
            "ΑΕΡΟΔΡΟΜΙΟ ΛΑΡΝΑΚΑΣ", "ΑΕΡΟΔΡΟΜΙΟ ΠΑΦΟΥ",
            "ΞΕΝΟΔΟΧΕΙΑ ΛΕΥΚΩΣΙΑΣ", "ΞΕΝΟΔΟΧΕΙΑ ΛΕΜΕΣΟΥ",
            "ΞΕΝΟΔΟΧΕΙΑ ΛΑΡΝΑΚΑΣ", "ΞΕΝΟΔΟΧΕΙΑ ΑΜΜΟΧΩΣΤΟΥ",
            "ΞΕΝΟΔΟΧΕΙΑ ΠΑΦΟΥ", "ΞΕΝΟΔΟΧΕΙΟ Α",
            "ΞΕΝΟΔΟΧΕΙΟ Β", "ΦΙΛΟΞΕΝΙΑ"
        ]
        bus_types = ["Mini Bus", "Standard Bus"]
        for pick in locations:
            for drop in locations:
                if pick != drop:
                    for btype in bus_types:
                        cur.execute('''INSERT INTO route_costs
                                    (pickup_location, dropoff_location, bus_type, cost_per_bus, route_budget)
                                    VALUES (?, ?, ?, ?, ?)''',
                                    (pick, drop, btype, 900, 10000))
    conn.commit()
    conn.close()

# --- Budget helper ---
def update_budget(req_id, action):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM buses WHERE request_id=?", (req_id,))
    buses = cur.fetchall()
    cur.execute("SELECT * FROM requests WHERE id=?", (req_id,))
    req = cur.fetchone()

    for bus in buses:
        cur.execute('''SELECT * FROM route_costs
                       WHERE pickup_location=? AND dropoff_location=? AND bus_type=?''',
                    (req['pickup_location'], req['dropoff_location'], bus['bus_type']))
        route = cur.fetchone()
        if route:
            amount = bus['quantity'] * route['cost_per_bus']
            if action == "deduct":
                new_budget = route['route_budget'] - amount
            elif action == "refund":
                new_budget = route['route_budget'] + amount
            else:
                continue
            cur.execute("UPDATE route_costs SET route_budget=? WHERE id=?",
                        (new_budget, route['id']))
    conn.commit()
    conn.close()

# --- Routes ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/request/new", methods=["POST"])
def new_request():
    data = request.json
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''INSERT INTO requests
                   (pickup_location, dropoff_location, passengers, pickup_date, pickup_time, employee)
                   VALUES (?, ?, ?, ?, ?, ?)''',
                (data['pickup_location'], data['dropoff_location'], data['passengers'],
                 data['pickup_date'], data['pickup_time'], data['employee']))
    req_id = cur.lastrowid

    for bus in data['buses']:
        cur.execute('''INSERT INTO buses (request_id, bus_type, quantity)
                       VALUES (?, ?, ?)''',
                    (req_id, bus['bus_type'], bus['quantity']))
    conn.commit()
    conn.close()

    update_budget(req_id, "deduct")
    return jsonify({"status": "ok"})

@app.route("/api/request/update/<int:req_id>", methods=["POST"])
def update_request(req_id):
    data = request.json
    conn = get_db_connection()
    cur = conn.cursor()

    # Fetch old request & buses
    cur.execute("SELECT * FROM requests WHERE id=?", (req_id,))
    old_req = cur.fetchone()
    cur.execute("SELECT * FROM buses WHERE request_id=?", (req_id,))
    old_buses = cur.fetchall()

    # Check if there are actual changes
    is_modified = False
    if (old_req["pickup_location"] != data["pickup_location"] or
        old_req["dropoff_location"] != data["dropoff_location"] or
        old_req["passengers"] != data["passengers"] or
        old_req["pickup_date"] != data["pickup_date"] or
        old_req["pickup_time"] != data["pickup_time"] or
        old_req["employee"] != data["employee"]):
        is_modified = True

    if len(old_buses) != len(data["buses"]):
        is_modified = True
    else:
        for old, new in zip(old_buses, data["buses"]):
            if old["bus_type"] != new["bus_type"] or old["quantity"] != new["quantity"]:
                is_modified = True
                break

    if is_modified:
        # Refund old budget
        update_budget(req_id, "refund")

        # Update basic info
        cur.execute('''UPDATE requests SET pickup_location=?, dropoff_location=?, passengers=?,
                       pickup_date=?, pickup_time=?, employee=?, status='Modified'
                       WHERE id=?''',
                    (data['pickup_location'], data['dropoff_location'], data['passengers'],
                     data['pickup_date'], data['pickup_time'], data['employee'], req_id))

        # Delete old buses and insert new ones
        cur.execute("DELETE FROM buses WHERE request_id=?", (req_id,))
        for bus in data['buses']:
            cur.execute('''INSERT INTO buses (request_id, bus_type, quantity)
                           VALUES (?, ?, ?)''',
                        (req_id, bus['bus_type'], bus['quantity']))
        conn.commit()
        conn.close()

        # Deduct new budget
        update_budget(req_id, "deduct")
    else:
        conn.close()

    return jsonify({"status": "ok"})

@app.route("/api/request/list")
def list_requests():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, pickup_location, dropoff_location, passengers, pickup_date, pickup_time, employee, status, created_at FROM requests ORDER BY id DESC")
    data = [dict(row) for row in cur.fetchall()]
    conn.close()
    return jsonify(data)

@app.route("/api/request/cancel/<int:req_id>", methods=["POST"])
def cancel_request(req_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM requests WHERE id=?", (req_id,))
    req = cur.fetchone()
    if req:
        cur.execute('''INSERT INTO history (request_id, pickup_location, dropoff_location, passengers,
                       pickup_date, pickup_time, employee, status, action, action_date)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                    (req['id'], req['pickup_location'], req['dropoff_location'], req['passengers'],
                     req['pickup_date'], req['pickup_time'], req['employee'], req['status'],
                     "Cancelled", datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        cur.execute("UPDATE requests SET status='Cancelled' WHERE id=?", (req_id,))
    conn.commit()
    conn.close()

    update_budget(req_id, "refund")
    return jsonify({"status": "ok"})

@app.route("/api/buses/list")
def list_buses():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM buses")
    data = [dict(row) for row in cur.fetchall()]
    conn.close()
    return jsonify(data)

@app.route("/api/bus/update/<int:bus_id>", methods=["POST"])
def update_bus(bus_id):
    data = request.json
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''UPDATE buses SET plate_number=?, driver_name=?, driver_phone=? WHERE id=?''',
                (data['plate_number'], data['driver_name'], data['driver_phone'], bus_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})

@app.route("/api/routes/list")
def list_routes():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM route_costs")
    data = [dict(row) for row in cur.fetchall()]
    conn.close()
    return jsonify(data)

@app.route("/api/routes/update/<int:route_id>", methods=["POST"])
def update_route(route_id):
    data = request.json
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("UPDATE route_costs SET cost_per_bus=?, route_budget=? WHERE id=?",
                (data['cost_per_bus'], data['route_budget'], route_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})

@app.route("/api/reports/data")
def reports_data():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''SELECT r.pickup_location || ' -> ' || r.dropoff_location || ' (' || b.bus_type || ')' AS route,
                          SUM(b.quantity) as count
                   FROM requests r
                   JOIN buses b ON r.id=b.request_id
                   WHERE r.status='Active' OR r.status='Modified'
                   GROUP BY r.pickup_location, r.dropoff_location, b.bus_type''')
    data = [{"route": row["route"], "count": row["count"]} for row in cur.fetchall()]
    conn.close()
    return jsonify(data)

@app.route("/api/request/pdf/<int:req_id>")
def request_pdf(req_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM requests WHERE id=?", (req_id,))
    req = cur.fetchone()
    cur.execute("SELECT * FROM buses WHERE request_id=?", (req_id,))
    buses = cur.fetchall()
    conn.close()

    pdf = FPDF()
    pdf.add_page()
    
    # Try to use DejaVu font if available, otherwise fall back to default
    try:
        pdf.add_font("DejaVu", "", "DejaVuSans.ttf", uni=True)
        pdf.set_font("DejaVu", "", 14)
    except:
        pdf.set_font("Arial", size=14)

    if req['status'] == "Modified":
        title = f"Τροποποιημένο Αίτημα Λεωφορείου (ID {req['id']})"
    elif req['status'] == "Cancelled":
        title = f"Ακυρωμένο Αίτημα Λεωφορείου (ID {req['id']})"
    else:
        title = f"Αίτημα Λεωφορείου (ID {req['id']})"

    pdf.cell(0, 10, title, ln=True)
    pdf.cell(0, 10, f"Κατάσταση: {req['status']}", ln=True)
    pdf.cell(0, 10, f"Ημερομηνία Καταχώρισης: {req['created_at']}", ln=True)
    pdf.cell(0, 10, f"Παραλαβή: {req['pickup_location']}", ln=True)
    pdf.cell(0, 10, f"Προορισμός: {req['dropoff_location']}", ln=True)
    pdf.cell(0, 10, f"Ημερομηνία Παραλαβής: {req['pickup_date']}", ln=True)
    pdf.cell(0, 10, f"Ώρα Παραλαβής: {req['pickup_time']}", ln=True)
    pdf.cell(0, 10, f"Αριθμός Ατόμων: {req['passengers']}", ln=True)
    pdf.cell(0, 10, f"Υπάλληλος: {req['employee']}", ln=True)

    pdf.cell(0, 10, "Λεωφορεία:", ln=True)
    for bus in buses:
        pdf.cell(0, 10, f"- {bus['bus_type']} x {bus['quantity']}", ln=True)

    filename = f"request_{req_id}.pdf"
    pdf.output(filename)
    return send_file(filename, as_attachment=True)

# Initialize database if it doesn't exist
if not os.path.exists(DB_FILE):
    init_db()

# --- Εκκίνηση server ---
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)