# Dahua Attendance Integration Documentation

This document describes how to use and maintain the Dahua Attendance Sync application and the automated real-time sync service.

## 1. Web Interface (Bulk Upload)

The web interface allows you to upload Excel or CSV files exported from Dahua SmartPSS or direct machine logs.

- **URL:** `http://localhost:5000` (or your configured server address)
- **Supported Formats:** `.csv`, `.xlsx`
- **Processing Logic:**
    - Automatically maps columns like `User ID`, `Time`, and `Event`.
    - Filters data to keep only the **first IN** and **last OUT** for each employee per day.
    - Pushes results to ERPNext Employee Checkin.

## 2. Automated Real-time Sync

The `dahua_auto_sync.py` script provides real-time synchronization by listening to the Dahua machine's event stream.

### Configuration

The synchronization details are stored in `config.json`:

```json
{
  "dahua": {
    "ip": "MACHINE_IP",
    "username": "admin",
    "password": "PASSWORD"
  },
  "erpnext": {
    "url": "http://103.213.111.121:8678/",
    "api_key": "cb64443e8fc55dc",
    "api_secret": "d2debc7cb075f84"
  }
}
```

### How to Run

To start the automated background service:

1. Open a terminal or command prompt.
2. Navigate to the project directory.
3. Activate the virtual environment:
   ```powershell
   .\venv\Scripts\activate
   ```
4. Run the sync script:
   ```bash
   python dahua_auto_sync.py
   ```

### Troubleshooting

- **Network Drops:** The script includes an automatic reconnection loop. It will attempt to reconnect every 10 seconds if the network or machine goes offline.
- **Authentication Errors:** Ensure the username and password in `config.json` match the Dahua machine's credentials.
- **Logs:** Check `dahua_sync.log` in the project root for detailed error messages and sync history.

## 3. Verification Plan

1. **Start the Script:** Run `python dahua_auto_sync.py` and ensure it says "Successfully connected".
2. **Trigger Event:** Walk in front of the Dahua face recognition terminal.
3. **Check Console:** The script should output `Event received` and `ERP Sync Success`.
4. **Verify ERPNext:** Log in to your ERPNext instance and check the `Employee Checkin` list to see the new record.
