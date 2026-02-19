# Dahua Biometric Attendance Sync Guide

This document explains how to set up and maintain the real-time attendance synchronization between Dahua Biometric machines and ERPNext HRMS.

## 1. System Overview
The system uses a Python middleware script (`dahua_auto_sync.py`) that:
1.  Connects to the Dahua machines via their HTTP CGI API.
2.  Listens for real-time events (Face Scans, RFID, Fingerprint).
3.  Extracts the `UserID` and `Log Type` (IN/OUT).
4.  Pushes the data immediately to the ERPNext `Employee Checkin` doctype.

---

## 2. Prerequisites
- **Python 3.10+** installed on the host computer.
- **Required Libraries**: `requests`.
  - Install via: `pip install requests`
- **Network**: The computer running the script must be able to "Ping" the Dahua machines and access the internet (for ERPNext).

---

## 3. Dahua Machine Configuration
To ensure the script can talk to the machines:
1.  **Enable CGI**: Log into the Dahua Web UI -> **Setting** -> **System** -> **Account** -> **Anonymous Login** (or ensure the API account has full privileges).
2.  **Date/Time Sync**: Ensure the Dahua machine time matches your local time (Setting -> System -> Date&Time).
3.  **Fixed IP**: Assign static IPs to the machines (e.g., `172.16.16.111` and `112`).

---

## 4. ERPNext Configuration
The script uses the `add_log_based_on_employee_field` method.
1.  **API Keys**: Generate an API Key and Secret for a User (System Manager/HR User).
2.  **Employee Mapping**:
    *   Open an **Employee** record in ERPNext.
    *   Find the field **"Attendance Device ID"** (or similar).
    *   Enter the Dahua UserID (e.g., `8687`) exactly as it is stored on the biometric machine.
    *   **Crucial**: If this mapping is missing, ERPNext will reject the logs.

---

## 5. Middleware Configuration (`config.json`)
Update the `config.json` file with your specific credentials:

```json
{
    "devices": [
        {
            "name": "Entry",
            "ip": "172.16.16.112",
            "username": "admin",
            "password": "YOUR_PASSWORD",
            "log_type": "IN"
        },
        {
            "name": "Exit",
            "ip": "172.16.16.111",
            "username": "admin",
            "password": "YOUR_PASSWORD",
            "log_type": "OUT"
        }
    ],
    "erpnext": {
        "url": "http://your-erpnext-url.com",
        "api_key": "YOUR_KEY",
        "api_secret": "YOUR_SECRET"
    }
}
```

---

## 6. Running the Service
Open a terminal in the project folder and run:
```powershell
python dahua_auto_sync.py
```

### Monitoring Logs:
The script creates a file called `dahua_sync.log`. You can check it to see:
- `Connection Success`: Confirms machine is online.
- `EVENT DETECTED`: Confirms a face scan was captured.
- `SYNC SUCCESS`: Confirms ERPNext accepted the record.

---

## 7. Advanced: Auto-Start on Windows (Screen-less)
To make the script run automatically when the computer starts:
1.  Create a file named `start_sync.bat` in the folder.
2.  Add this content:
    ```batch
    @echo off
    cd /d "C:\Path\To\Your\Folder"
    python dahua_auto_sync.py
    pause
    ```
3.  Press `Win + R`, type `shell:startup`, and hit Enter.
4.  Paste a **shortcut** of your `.bat` file into that folder.

---

## 8. Troubleshooting
- **Network Error**: Ensure you can ping the machine IP. Check if your firewall is blocking Port 80.
- **401 Unauthorized**: Double-check the machine password in `config.json`.
- **404 Not Found**: Verify the ERPNext URL and ensure the HRMS module is installed.
- **Log Type issues**: Ensure `log_type` is set correctly to "IN" or "OUT" in the config for the respective machines.
