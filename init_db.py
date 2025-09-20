import sqlite3
import os

DB_FILE = "bus_system.db"

def get_db_connection():
    """Δημιουργεί και επιστρέφει μια σύνδεση στη βάση δεδομένων."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Δημιουργεί όλους τους πίνακες της βάσης δεδομένων και εισάγει αρχικά δεδομένα."""
    conn = get_db_connection()
    cur = conn.cursor()

    # Πίνακας requests
    cur.execute('''CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pickup_location TEXT,
                    dropoff_location TEXT,
                    passengers INTEGER,
                    pickup_date TEXT,
                    pickup_time TEXT,
                    employee TEXT,
                    status TEXT DEFAULT 'Active'
                )''')

    # Πίνακας buses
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

    # Πίνακας route_costs (κόστος ανά διαδρομή + τύπο λεωφορείου)
    cur.execute('''CREATE TABLE IF NOT EXISTS route_costs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pickup_location TEXT,
                    dropoff_location TEXT,
                    bus_type TEXT,
                    cost_per_bus INTEGER,
                    route_budget INTEGER
                )''')

    # Πίνακας history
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

    # Εισαγωγή αρχικών διαδρομών εάν ο πίνακας είναι κενός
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
        print("Αρχικές διαδρομές εισήχθησαν επιτυχώς.")
    else:
        print("Ο πίνακας route_costs δεν είναι κενός. Παραλείπεται η εισαγωγή αρχικών διαδρομών.")

    conn.commit()
    conn.close()
    print("Η βάση δεδομένων αρχικοποιήθηκε επιτυχώς.")

if __name__ == "__main__":
    if os.path.exists(DB_FILE):
        print(f"Προσοχή: Η βάση δεδομένων '{DB_FILE}' υπάρχει ήδη.")
        delete_confirm = input("Θέλετε να τη διαγράψετε και να την αρχικοποιήσετε από την αρχή; (Ναι/Όχι): ")
        if delete_confirm.lower() == 'ναι':
            try:
                os.remove(DB_FILE)
                print(f"Η βάση δεδομένων '{DB_FILE}' διαγράφηκε.")
                init_db()
            except PermissionError:
                print(f"Σφάλμα: Δεν είναι δυνατή η διαγραφή του αρχείου '{DB_FILE}'. Βεβαιωθείτε ότι δεν χρησιμοποιείται από άλλη εφαρμογή.")
                print("Παρακαλώ κλείστε οποιοδήποτε πρόγραμμα διαχείρισης βάσεων δεδομένων (π.χ. DB Browser for SQLite) και προσπαθήστε ξανά.")
            except Exception as e:
                print(f"Παρουσιάστηκε ένα μη αναμενόμενο σφάλμα κατά τη διαγραφή του αρχείου: {e}")
        else:
            print("Η αρχικοποίηση ακυρώθηκε.")
    else:
        init_db()
