import json
import requests
from requests.auth import HTTPDigestAuth
import time
import re
import logging
import os
import threading
import sqlite3
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler

# Configure logging with rotation (10MB max, 5 backups)
log_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
log_handler = RotatingFileHandler('dahua_sync.log', maxBytes=10*1024*1024, backupCount=5)
log_handler.setFormatter(log_formatter)

logger = logging.getLogger()
logger.setLevel(logging.INFO)
logger.addHandler(log_handler)
# Also log to console for visibility
console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)
logger.addHandler(console_handler)

try:
    import dahua_sdk_wrapper # Import our new SDK wrapper
except ImportError:
    dahua_sdk_wrapper = None
    logging.warning("dahua_sdk_wrapper.py not found. SDK Backfill disabled.")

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
            
            # Table to track the last successful sync time for each DEVICE (for Backfill)
            conn.execute('''
                CREATE TABLE IF NOT EXISTS device_status (
                    device_ip TEXT PRIMARY KEY,
                    last_sync_timestamp TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            # Table to track successfully synced logs (to prevent duplicates)
            conn.execute('''
                CREATE TABLE IF NOT EXISTS synced_logs (
                    employee_id TEXT,
                    timestamp TEXT,
                    log_type TEXT,
                    PRIMARY KEY (employee_id, timestamp, log_type)
                )
            ''')
        logging.info("Offline storage & Device status database initialized.")
    except Exception as e:
        logging.error(f"Failed to initialize database: {e}")

def is_already_synced(employee_id, timestamp, log_type):
    """Check if this specific log has already been successfully synced."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM synced_logs WHERE employee_id = ? AND timestamp = ? AND log_type = ?",
                (str(employee_id), timestamp, log_type)
            )
            return cursor.fetchone() is not None
    except Exception:
        return False

def mark_as_synced(employee_id, timestamp, log_type):
    """Mark a log as successfully synced."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO synced_logs (employee_id, timestamp, log_type) VALUES (?, ?, ?)",
                (str(employee_id), timestamp, log_type)
            )
    except Exception as e:
        logging.error(f"Failed to mark log as synced: {e}")

def update_device_sync_time(device_ip, timestamp_str):
    """Update the last successful sync time for a device."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO device_status (device_ip, last_sync_timestamp) VALUES (?, ?)",
                (device_ip, timestamp_str)
            )
    except Exception as e:
        logging.error(f"Failed to update device status: {e}")

def get_last_device_sync_time(device_ip):
    """Get the last successful sync time for a device."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT last_sync_timestamp FROM device_status WHERE device_ip = ?", (device_ip,))
            row = cursor.fetchone()
            if row:
                return row[0]
            return None
    except Exception as e:
        return None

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

def send_to_erp(erp_config, employee_id, log_type, device_name, override_timestamp=None):
    current_time = time.time()
    
    # Use the original swipe time if provided (for Backfill), otherwise use current time
    timestamp = override_timestamp if override_timestamp else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Solve the 5-hour shift issue by manually adjusting the hours
    # This avoids the "offset-aware" 500 error in the ERP
    hour_offset = erp_config.get('hour_offset', 0)
    if hour_offset != 0:
        try:
            # Try to handle both formats (Dahua uses space, ISO uses T)
            clean_ts = timestamp.replace('T', ' ').split('.')[0] # Remove fractional seconds if any
            dt_obj = datetime.strptime(clean_ts, "%Y-%m-%d %H:%M:%S")
            dt_obj = dt_obj + timedelta(hours=int(hour_offset))
            timestamp = dt_obj.strftime("%Y-%m-%d %H:%M:%S")
        except Exception as e:
            logging.error(f"Time adjustment failed: {e}")

    # 1. Database-backed duplicate check (Precise prevention)
    if is_already_synced(employee_id, timestamp, log_type):
        return

    # 2. In-memory debounce (Speed)
    cache_key = f"{employee_id}_{log_type}_{timestamp}" 
    if cache_key in last_sync_cache:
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
            logging.info(f"[{device_name}] SYNC SUCCESS: {employee_id} at {timestamp}")
            sent_successfully = True
            mark_as_synced(employee_id, timestamp, log_type)
            
        elif 400 <= response.status_code < 500:
            resp_text = response.text
            # If ERP says it's a duplicate or can't find employee, we mark as synced 
            # so we stop wasting requests on this record.
            if "already has a log with the same timestamp" in resp_text:
                logging.info(f"[{device_name}] ALREADY REGISTERED: User {employee_id} at {timestamp}")
            elif "No Employee found" in resp_text:
                logging.warning(f"[{device_name}] MAPPING ERROR: User {employee_id} not found in ERP. Skipping.")
            else:
                logging.warning(f"[{device_name}] IGNORED: User {employee_id} rejected by ERP ({response.status_code}).")
            
            mark_as_synced(employee_id, timestamp, log_type)
            return 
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
                    
                    if is_already_synced(emp_id, ts, l_type):
                        conn.execute("DELETE FROM offline_logs WHERE id = ?", (row_id,))
                        conn.commit()
                        continue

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
                            mark_as_synced(emp_id, ts, l_type)
                            conn.execute("DELETE FROM offline_logs WHERE id = ?", (row_id,))
                            conn.commit()
                        elif 400 <= response.status_code < 500:
                            resp_text = response.text
                            if "already has a log with the same timestamp" in resp_text:
                                logging.info(f"[Offline Sync] Already exists in ERP: {emp_id} ({ts})")
                                mark_as_synced(emp_id, ts, l_type)
                                conn.execute("DELETE FROM offline_logs WHERE id = ?", (row_id,))
                                conn.commit()
                                continue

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
                
                buffer = ""
                for line in r.iter_lines():
                    if line:
                        line_str = line.decode('utf-8', errors='ignore')
                        buffer += line_str
                        
                        # Dahua CGI events end with a newline after the data
                        # We search for UserID and Time in the accumulated buffer
                        match_user = re.search(r'"UserID"\s*:\s*"(.*?)"', buffer)
                        match_time = re.search(r'"Time"\s*:\s*"(.*?)"', buffer)
                        
                        if match_user and match_time:
                            user_id = match_user.group(1)
                            event_time = match_time.group(1)
                            
                            # Clean up buffer once we have a match
                            buffer = ""
                            
                            if user_id and user_id not in ["FFFFFF", "0", "000000"]:
                                # We have both ID and Time from the machine now
                                send_to_erp(erp_config, user_id, l_type, d_name, override_timestamp=event_time)
                                update_device_sync_time(d_ip, event_time)
                        
                        # If buffer gets too large without a match, clear it (safety)
                        if len(buffer) > 5000:
                            buffer = ""
                                    
        except Exception as e:
            logging.error(f"[{d_name}] Connection dropped: {e}. Reconnecting in 10s...")
            time.sleep(10)

def backfill_thread_func(devices_config, erp_config):
    """Background thread to query old logs from devices (Backfill)."""
    if not dahua_sdk_wrapper: return
    
    # Initialize SDK
    if not dahua_sdk_wrapper.init_sdk():
        return

    logging.info("Backfill Service Started (SDK).")
    
    while True:
        try:
            for dev in devices_config:
                ip = dev['ip']
                last_sync = get_last_device_sync_time(ip)
                
                if not last_sync:
                    # First run ever? Or DB cleared. 
                    # Maybe default to 1 hour ago?
                    start_dt = datetime.fromtimestamp(time.time() - 3600)
                else:
                    try:
                        start_dt = datetime.strptime(last_sync, "%Y-%m-%d %H:%M:%S")
                    except:
                        start_dt = datetime.fromtimestamp(time.time() - 3600)

                # If last sync was > 10 minutes ago, trigger backfill
                now = datetime.now()
                if (now - start_dt).total_seconds() > 600:
                    logging.debug(f"[{ip}] Gap detected (Last Sync: {last_sync}). Triggering Backfill...")
                    
                    logs = dahua_sdk_wrapper.fetch_logs(dev, start_dt, now)
                    
                    if logs is not None: # ONLY update if login/connection was successful
                        if logs:
                            logging.info(f"[{ip}] Backfill process: Sending {len(logs)} logs.")
                            for log in logs:
                                send_to_erp(erp_config, log['UserID'], dev['log_type'], dev['name'], override_timestamp=log['Time'])
                        
                        # Advance the marker to the end of the search window we just completed.
                        # This prevents scanning the same period again.
                        update_device_sync_time(ip, now.strftime("%Y-%m-%d %H:%M:%S"))
                    else:
                        logging.warning(f"[{ip}] Backfill skipped (Connection failed).")
            
            time.sleep(300) # Check every 5 minutes
            
        except Exception as e:
            logging.error(f"Backfill thread error: {e}")
            time.sleep(60)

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

    # Start Backfill thread (SDK)
    backfill_thread = threading.Thread(target=backfill_thread_func, args=(config['devices'], erp), daemon=True)
    backfill_thread.start()

    # Start device listener threads
    for dev in config['devices']:
        t = threading.Thread(target=listen_to_device, args=(dev, erp), daemon=True)
        t.start()
    
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        logging.info("Service Stopped.")
        if dahua_sdk_wrapper:
            dahua_sdk_wrapper.cleanup_sdk()

if __name__ == "__main__":
    main()
