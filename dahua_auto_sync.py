import json
import requests
from requests.auth import HTTPDigestAuth
import time
import re
import logging
import os
import threading
import sqlite3
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("dahua_sync.log"),
        logging.StreamHandler()
    ]
)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'attendance_cache.db')

def load_config():
    try:
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"Failed to load config.json: {e}")
        return None

def init_db():
    """Initialize the SQLite database for offline storage."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS offline_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id TEXT,
                    timestamp TEXT,
                    log_type TEXT,
                    device_id TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
        logging.info("Offline storage database initialized.")
    except Exception as e:
        logging.error(f"Failed to initialize database: {e}")

def save_offline_log(employee_id, timestamp, log_type, device_id):
    """Save a failed log to the local database."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute(
                "INSERT INTO offline_logs (employee_id, timestamp, log_type, device_id) VALUES (?, ?, ?, ?)",
                (employee_id, timestamp, log_type, device_id)
            )
        logging.info(f"Saved offline log for User {employee_id} at {timestamp}")
    except Exception as e:
        logging.error(f"Failed to save offline log: {e}")

last_sync_cache = {}

def send_to_erp(erp_config, employee_id, log_type, device_name):
    current_time = time.time()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cache_key = f"{employee_id}_{log_type}"
    if cache_key in last_sync_cache:
        # 30 second debounce to prevent multiple logs for one scan
        if current_time - last_sync_cache[cache_key] < 30:
            return
            
    last_sync_cache[cache_key] = current_time
    
    payload = {
        "employee_field_value": str(employee_id),
        "timestamp": timestamp,
        "log_type": log_type,
        "device_id": f"Dahua_{device_name}"
    }
    
    url = f"{erp_config['url'].rstrip('/')}/api/method/hrms.hr.doctype.employee_checkin.employee_checkin.add_log_based_on_employee_field"
    
    sent_successfully = False
    try:
        logging.info(f"[{device_name}] Pushing Scan: User {employee_id} ({log_type})")
        response = requests.post(
            url, json=payload, 
            auth=(erp_config['api_key'], erp_config['api_secret']), 
            timeout=10
        )
        if response.status_code == 200:
            logging.info(f"[{device_name}] SYNC SUCCESS: {employee_id}")
            sent_successfully = True
        elif 400 <= response.status_code < 500:
            logging.warning(f"[{device_name}] IGNORED: User {employee_id} rejected by ERP ({response.status_code}). Response: {response.text}")
            return # Do not save to offline logs
        else:
            logging.error(f"[{device_name}] ERP Error: {response.status_code} - {response.text}")
    except Exception as e:
        logging.error(f"[{device_name}] Network Error to ERP: {e}")

    # Fallback to local storage if sync failed
    if not sent_successfully:
        save_offline_log(employee_id, timestamp, log_type, device_name)

def process_offline_queue(erp_config):
    """Background thread to retry sending offline logs."""
    logging.info("Started offline queue processor thread.")
    while True:
        try:
            with sqlite3.connect(DB_FILE) as conn:
                cursor = conn.cursor()
                # Process oldest logs first
                cursor.execute("SELECT id, employee_id, timestamp, log_type, device_id FROM offline_logs ORDER BY id ASC LIMIT 5")
                rows = cursor.fetchall()

                if not rows:
                    time.sleep(30) # Sleep longer if no pending logs
                    continue

                for row in rows:
                    row_id, emp_id, ts, l_type, dev_id = row
                    
                    url = f"{erp_config['url'].rstrip('/')}/api/method/hrms.hr.doctype.employee_checkin.employee_checkin.add_log_based_on_employee_field"
                    payload = {
                        "employee_field_value": str(emp_id),
                        "timestamp": ts,
                        "log_type": l_type,
                        "device_id": f"Dahua_{dev_id}"
                    }

                    try:
                        response = requests.post(
                            url, json=payload,
                            auth=(erp_config['api_key'], erp_config['api_secret']),
                            timeout=10
                        )
                        
                        if response.status_code == 200:
                            logging.info(f"[Offline Sync] Successfully pushed saved log: {emp_id} ({ts})")
                            conn.execute("DELETE FROM offline_logs WHERE id = ?", (row_id,))
                            conn.commit()
                        elif 400 <= response.status_code < 500:
                            logging.warning(f"[Offline Sync] DROPPED: Saved log for User {emp_id} rejected by ERP ({response.status_code}). Removing from queue.")
                            conn.execute("DELETE FROM offline_logs WHERE id = ?", (row_id,))
                            conn.commit()
                        else:
                            logging.warning(f"[Offline Sync] Failed to push {emp_id}. Status: {response.status_code}. Retrying later.")
                            # Don't delete, simply break to retry later after sleep
                            
                    except Exception as e:
                        logging.error(f"[Offline Sync] Connection error: {e}")
                        break # Break inner loop to wait before retrying
                
            time.sleep(5) # Short sleep between batches

        except Exception as e:
            logging.error(f"Offline queue processor crashed: {e}")
            time.sleep(30)

def listen_to_device(device_config, erp_config):
    d_name = device_config['name']
    d_ip = device_config['ip']
    l_type = device_config['log_type']
    
    auth = HTTPDigestAuth(device_config['username'], device_config['password'])
    # Subscribe to ALL events to catch _DoorFace_ and AccessControl
    url = f"http://{d_ip}/cgi-bin/eventManager.cgi?action=attach&codes=[All]"
    
    while True:
        try:
            logging.info(f"[{d_name}] Connecting to machine at {d_ip}...")
            with requests.get(url, auth=auth, stream=True, timeout=(10, None)) as r:
                if r.status_code != 200:
                    logging.error(f"[{d_name}] Connection failed ({r.status_code}). verify CGI is enabled.")
                    time.sleep(20)
                    continue
                
                logging.info(f"[{d_name}] Connected and Listening for face scans...")
                
                for line in r.iter_lines():
                    if line:
                        line_str = line.decode('utf-8', errors='ignore')
                        
                        # Match "UserID" : "8687"
                        match = re.search(r'"UserID"\s*:\s*"(.*?)"', line_str)
                        if match:
                            user_id = match.group(1)
                            # Ignore FFFFFF (failed recognition) and empty IDs
                            if user_id and user_id not in ["FFFFFF", "0", "000000"]:
                                send_to_erp(erp_config, user_id, l_type, d_name)
                                    
        except Exception as e:
            logging.error(f"[{d_name}] Connection dropped: {e}. Reconnecting in 10s...")
            time.sleep(10)

def main():
    config = load_config()
    if not config: return
    
    # Initialize the local database
    init_db()
    
    logging.info("Starting Dahua Attendance Sync Service...")
    
    erp = config['erpnext']
    
    # Start the offline queue processor thread
    queue_thread = threading.Thread(target=process_offline_queue, args=(erp,), daemon=True)
    queue_thread.start()

    # Start device listener threads
    for dev in config['devices']:
        t = threading.Thread(target=listen_to_device, args=(dev, erp), daemon=True)
        t.start()
    
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        logging.info("Service Stopped.")

if __name__ == "__main__":
    main()
