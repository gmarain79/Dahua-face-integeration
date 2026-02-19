from flask import Flask, render_template, request, redirect, flash, jsonify
from werkzeug.utils import secure_filename
import threading, os
import pandas as pd
import requests
from datetime import timedelta

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"csv", "xlsx"}

ERP_URL = "http://103.213.111.135:8070/"
API_KEY = "18d856bbe3c01c1"
API_SECRET = "efb28d15c413070"
API_METHOD = "/api/method/hrms.hr.doctype.employee_checkin.employee_checkin.add_log_based_on_employee_field"
HEADERS = {"Content-Type": "application/json"}

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.secret_key = "supersecretkey"

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

progress = {"total": 0, "done": 0, "status": "idle"}
results = []

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def make_timestamp(ts):
    dt = pd.to_datetime(ts)
    return dt.strftime("%Y-%m-%d %H:%M:%S.000000")

def determine_log_type(event):
    if not isinstance(event, str):
        return None
    s = event.lower()
    if "in" in s or "check in" in s or "entry" in s:
        return "IN"
    if "out" in s or "check out" in s or "exit" in s:
        return "OUT"
    return None

def send_log(employee_number, timestamp, log_type=None, device_id=None):
    payload = {
        "employee_field_value": str(employee_number),
        "timestamp": timestamp,
        "skip_auto_attendance": 0
    }
    if log_type: payload["log_type"] = log_type
    if device_id: payload["device_id"] = str(device_id)
    try:
        r = requests.post(ERP_URL + API_METHOD, json=payload, headers=HEADERS, auth=(API_KEY, API_SECRET), timeout=30)
        return r.json()
    except Exception as e:
        return {"error": str(e)}

# def process_file(path):
#     global progress, results

#     if path.lower().endswith(".csv"):
#         df = pd.read_csv(path, dtype=str)
#     else:
#         df = pd.read_excel(path, dtype=str)

#     cols = {c.strip(): c for c in df.columns}
#     time_col = cols.get("Time") or cols.get("Timestamp") or list(df.columns)[0]
#     user_col = cols.get("User ID") or cols.get("Employee ID") or "User ID"
#     event_col = cols.get("Attendance Event") or cols.get("Event") or "Attendance Event"
#     device_col = cols.get("Device") or cols.get("Device ID") or None

#     df[time_col] = pd.to_datetime(df[time_col])

#     df = df.sort_values(by=[user_col, time_col])

#     df["log_type"] = df[event_col].apply(determine_log_type)
#     df = df.drop_duplicates(subset=[user_col, "log_type", time_col], keep="first")
#     df = df.reset_index(drop=True)

#     progress = {"total": len(df), "done": 0, "status": "processing"}
#     results.clear()

#     for idx, row in df.iterrows():
#         emp_id = row.get(user_col)
#         ts = make_timestamp(row.get(time_col))
#         log_type = row.get("log_type")
#         device = row.get(device_col) if device_col else None

#         if pd.isna(emp_id) or pd.isna(ts) or pd.isna(log_type):
#             results.append({"row": idx, "user": emp_id, "timestamp": ts, "log_type": log_type,
#                             "response": "Skipped: missing data", "status": "failed"})
#         else:
#             resp = send_log(emp_id, ts, log_type, device)
#             status = "success" if "error" not in resp else "failed"
#             results.append({"row": idx, "user": emp_id, "timestamp": ts, "log_type": log_type,
#                             "response": resp, "status": status})

#         progress["done"] += 1

#     progress["status"] = "completed"


def process_file(path):
    global progress, results

    # ----------- READ FILE -----------
    if path.lower().endswith(".csv"):
        df = pd.read_csv(path, dtype=str)
    else:
        df = pd.read_excel(path, dtype=str)

    # ----------- COLUMN MAPPING -----------
    cols = {c.strip(): c for c in df.columns}

    time_col = cols.get("Time") or cols.get("Timestamp") or list(df.columns)[0]
    user_col = cols.get("User ID") or cols.get("Employee ID") or "User ID"
    event_col = cols.get("Attendance Event") or cols.get("Event") or "Attendance Event"
    device_col = cols.get("Device") or cols.get("Device ID") or None

    # ----------- BASIC CLEANING -----------
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df["log_type"] = df[event_col].apply(determine_log_type)

    # drop rows missing required data
    df = df.dropna(subset=[time_col, user_col, "log_type"])

    # sort by user + time
    df = df.sort_values(by=[user_col, time_col]).reset_index(drop=True)

    # add date column for grouping
    df["date"] = df[time_col].dt.date

    # ----------- ADVANCED CLEANING RULES -----------
    # goal:
    # keep only FIRST IN + LAST OUT for each (user_id, date)
    cleaned = []

    for (user, day), group in df.groupby([user_col, "date"]):
        group_in = group[group["log_type"] == "IN"]
        group_out = group[group["log_type"] == "OUT"]

        # first IN
        if not group_in.empty:
            cleaned.append(group_in.iloc[0])

        # last OUT
        if not group_out.empty:
            cleaned.append(group_out.iloc[-1])

    df = pd.DataFrame(cleaned)

    # final ordering before processing
    df = df.sort_values(by=[user_col, time_col]).reset_index(drop=True)

    # initialize progress bar
    progress = {"total": len(df), "done": 0, "status": "processing"}
    results.clear()

    # ----------- SEND TO ERP API -----------
    for idx, row in df.iterrows():
        emp_id = row.get(user_col)
        ts = make_timestamp(row.get(time_col))
        log_type = row.get("log_type")
        device = row.get(device_col) if device_col else None

        if pd.isna(emp_id) or pd.isna(ts) or pd.isna(log_type):
            results.append({
                "row": idx,
                "user": emp_id,
                "timestamp": ts,
                "log_type": log_type,
                "response": "Skipped: missing data",
                "status": "failed"
            })
        else:
            resp = send_log(emp_id, ts, log_type, device)
            status = "success" if "error" not in resp else "failed"

            results.append({
                "row": idx,
                "user": emp_id,
                "timestamp": ts,
                "log_type": log_type,
                "response": resp,
                "status": status
            })

        progress["done"] += 1

    progress["status"] = "completed"



@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        if "file" not in request.files:
            flash("No file part")
            return redirect(request.url)
        file = request.files["file"]
        if file.filename == "":
            flash("No file selected")
            return redirect(request.url)
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(path)

            thread = threading.Thread(target=process_file, args=(path,))
            thread.start()

            return redirect("/progress")
        else:
            flash("Allowed file types: CSV, XLSX")
            return redirect(request.url)

    return render_template("index.html")

@app.route("/progress")
def progress_page():
    return render_template("progress.html")

@app.route("/progress_status")
def progress_status():
    return jsonify(progress)

@app.route("/results")
def results_page():
    return render_template("results.html", results=results)

if __name__ == "__main__":
    app.run(debug=True)
