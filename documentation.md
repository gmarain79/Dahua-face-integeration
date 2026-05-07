# Dahua Face Attendance Sync System - Documentation

## 1. Overview
This system provides **automatic, hardware-synchronized** attendance logging from Dahua Face Recognition machines (Entry/Exit) to **ERPNext**. It is a mission-critical service designed to ensure **zero data loss**, even during machine downtime, server outages, or network connectivity issues.

The system utilizes the **Official Dahua NetSDK** (Python Edition) for robust data retrieval and a secondary **HTTP Event Stream listener** for real-time responsiveness.

---

## 2. Key Features

### 🚀 Zero Data Loss Guarantee
*   **Automated Backfill**: If a machine goes offline, the script tracks the "Last Sync" timestamp. When the machine returns, it automatically retrieves all missing records from the machine's internal storage and pushes them to the ERP.
*   **Offline Queue**: If the ERP server is unreachable, logs are cached in a local SQLite database (`attendance_cache.db`) and pushed automatically once the connection is restored.
*   **Machine-Time Sync**: All heartbeats and event timestamps are based on the **Machine's internal clock**, preventing data gaps caused by clock drift between servers and hardware.

### 🛡️ Robust & Self-Healing
*   **Auto-Reconnect**: The script monitors all connections. If a device drops, it will wait and retry indefinitely without requiring a manual restart.
*   **Duplicate Prevention**: Built-in debouncing ensures that single scans aren't uploaded multiple times.

### 📊 Web Portal
A lightweight Flask website is included for **manual bulk uploads** via Excel/CSV files, ensuring you have a fallback for any edge cases.

---

## 3. System Components

### A. Main Sync Service (`dahua_auto_sync.py`)
The primary background worker. It handles:
*   **Real-Time Listener**: Subscribes to face events for immediate syncing.
*   **Backfill Thread**: Periodically checks for gaps in data and recovers historical logs.
*   **Queue Processor**: Manages the local SQLite database for offline ERP recovery.

### B. SDK Wrapper (`dahua_sdk_wrapper.py`)
Provides a clean Python interface to the official Dahua NetSDK. This file manages:
*   Secure High-Level Authentication.
*   Retrieval of hardware internal clocks.
*   Querying of historical logs using the machine's native database.

### C. Web Portal (`app.py`)
A portal for admins to perform manual tasks.
*   **URL**: `http://localhost:5000` (Default).
*   **Manual Uploads**: Process standard Dahua export files (.xlsx / .csv).
*   **ERP Push**: Automatically processes "First IN" and "Last OUT" logic for manual files.

### D. Configuration (`config.json`)
The central settings file.
*   `devices`: Configuration for IPs, credentials, and log types (Entry/Exit).
*   `erpnext`: API Keys and URL for the ERPNext instance.

---

## 4. Installation & Setup

### Prerequisites
*   Python 3.10+ (64-bit recommended).
*   Dahua SDK DLLs (`dhnetsdk.dll`, `dhconfigsdk.dll`, `Infra.dll`) placed in the project root.

### Installation Steps
1.  Install Python dependencies:
    ```cmd
    pip install -r requirements.txt
    ```
2.  Configure your devices and ERP details in `config.json`.
3.  Start the service:
    ```cmd
    python dahua_auto_sync.py
    ```

---

## 5. Maintenance & Logs

### Log Files
*   **`dahua_sync.log`**: The main operational log. Check this for sync confirmations and machine status.
*   **`flask.log`**: Logs related to the web portal and manual uploads.

### Database (`attendance_cache.db`)
*   **`device_status`**: Stores the absolute "Sync Marker" for each device (using machine time).
*   **`offline_logs`**: Stores the temporary queue of logs waiting to be sent to ERP.

---

## 6. Troubleshooting

### Issue: Logs show "Login failed... Error: -2147483538"
*   **Meaning**: `NET_MAX_USER_OUT` (Error 110). Too many concurrent connections to the Dahua machine.
*   **Fix**: The script will automatically wait and retry. Ensure no other software (like SmartPSS) is hogging all available connections on the machine.

### Issue: Time mismatch between ERP and Machine
*   **Solution**: The system now uses **Machine Time**. Ensure the machines themselves have their clocks synchronized via NTP if you require them to match your local time exactly.

### Issue: Script fails to start after an edit
*   **Solution**: Ensure no "ghost" instances of Python are running. Close the command prompt and restart it to ensure the latest code is loaded into memory.
