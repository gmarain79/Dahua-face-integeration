# Dahua Face Attendance Sync System - Documentation

## Overview
This system provides **automatic, real-time synchronization** of employee attendance logs from Dahua Face Recognition machines (Entry/Exit) to **ERPNext**. It also includes a **Flask-based Web Portal** for manually uploading attendance files if needed.

## Key Features
1.  **Real-Time Sync**: Pushes check-in/check-out events to ERPNext instantly.
2.  **Offline Recovery**:
    *   **ERP Offline**: Automatically caches logs to a local database (`attendance_cache.db`).
    *   **Auto-Retry**: A background process retries sending failed logs once the ERP is back online.
3.  **Duplicate Prevention**: Debounced sync to prevent multiple logs for a single scan.
4.  **Web Portal**: Upload Excel/CSV files for manual bulk attendance processing.

---

## 2. System Components

### A. Automatic Sync Service (`dahua_auto_sync.py`)
This is the core background service.
*   **Log File**: `dahua_sync.log` (All events, errors, and success messages).
*   **Database**: `attendance_cache.db` (SQLite file for offline storage).
*   **Functionality**:
    *   Connects to configured Dahua devices via HTTP Event Stream.
    *   Listens for `AccessControl` or `FaceRecognition` events.
    *   Extracts `UserID` and sends it to the configured ERPNext API.
    *   Handles **network failures** by saving data locally and retrying later.

### B. Web Portal (`app.py`)
A lightweight website for manual tasks.
*   **URL**: `http://localhost:5000` (Default).
*   **Features**:
    *   **Upload Attendance File**: Process standard Dahua export files (.xlsx / .csv).
    *   **Logic**: Automatically identifies the "First IN" and "Last OUT" for each employee per day.
    *   **Push**: Sends processed data to ERPNext.

### C. Configuration (`config.json`)
The central settings file. **Do not modify code; modify this file.**
*   `devices`: List of Dahua machines (IP, Username, Password, Log Type).
*   `erpnext`: URL and API Keys for your ERP instance.

---

## 3. Installation & Setup

### Prerequisites
*   Python 3.10+ installed.
*   Pip (Python Package Manager).

### Installation Steps
1.  Open Command Prompt (CMD) in the project folder.
2.  Install dependencies:
    ```cmd
    pip install -r requirments.txt
    ```

---

## 4. How to Enable Backfill (Offline Recovery)
The script includes a **Backfill Logic** to recover logs missed when the *machine* was offline or disconnected. This requires the Dahua NetSDK.

### Steps to Enable:
1.  **Download Dahua NetSDK (Windows)**: Search for "General_NetSDK_Eng_Win64" (or similar).
2.  **Extract DLLs**: Locate the folder `libs/win64/` (or `libs/win32` if using 32-bit Python).
3.  **Copy Files**: Copy `dhnetsdk.dll` and `dhconfigsdk.dll` (and other `.dll` dependencies in that folder) into the **same folder** as `dahua_auto_sync.py`.
4.  **Restart Script**: Run `python dahua_auto_sync.py`.
5.  **Verify**: Check the logs. You should see `Backfill Service Started (SDK).` instead of the "SDK DLL not found" warning.

---

## 5. How to Run

### Method 1: Start Automatic Sync (Recommended)
This runs the background listener. Keep this window open.
```cmd
python dahua_auto_sync.py
```
*   **To Stop**: Press `Ctrl + C`.

### Method 2: Start Web Portal (Optional)
If you need to upload manual files.
```cmd
python app.py
```
*   Open your browser and go to `http://127.0.0.1:5000`.

---

## 5. Troubleshooting

### Issue: "ERP is Offline" / Network Error
*   **Behavior**: The script will show "Network Error to ERP".
*   **Solution**: Do nothing. The script automatically saves the data to `attendance_cache.db`.
*   **Recovery**: When the ERP comes back online, you will see messages like `[Offline Sync] Successfully pushed saved log`.

### Issue: "501 Not Implemented"
*   **Cause**: The device firmware does not support the HTTP log query command.
*   **Solution**: This affects *retrieving past logs* (backfill). Real-time sync usually works fine. If you need historical logs from a 501 device, you must use the SDK (requires further development).

### Issue: "File Locked" / EBUSY Error
*   **Cause**: You have multiple instances of the script running.
*   **Solution**:
    1.  Open Task Manager.
    2.  End all `python.exe` processes.
    3.  Restart *only one* instance of `dahua_auto_sync.py`.

---

## 6. Project Structure
*   `app.py` - Web Server logic.
*   `dahua_auto_sync.py` - Main Sync Service.
*   `config.json` - Settings.
*   `requirments.txt` - Python libraries.
*   `attendance_cache.db` - Local offline storage (Created automatically).
*   `dahua_sync.log` - Application logs.
