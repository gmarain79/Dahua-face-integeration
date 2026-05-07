# Dahua Attendance Sync - Linux Migration Guide

This folder contains everything you need to run the Dahua Attendance Synchronization service on a Linux server (integrated with Frappe ERP).

## 1. Preparation
1.  Compress this `linux_distribution` folder into a ZIP file.
2.  Upload the ZIP to your Linux server (e.g., using SCP or FileZilla).
3.  Unzip it on the server:
    ```bash
    unzip linux_distribution.zip
    cd linux_distribution
    ```

## 2. Installation
Run the automated setup script:
```bash
chmod +x setup_linux.sh
./setup_linux.sh
```

## 3. Configuration
Edit `config.json` with your Frappe ERP credentials and Dahua device details:
```bash
nano config.json
```

## 4. Running as a Background Service (Recommended)
To ensure the sync runs 24/7 even after you close your terminal:

1.  Edit the service file to match your server paths:
    ```bash
    nano dahua_sync.service
    ```
    *   Change `User=youruser` to your Linux username.
    *   Change `/path/to/linux_distribution` to the actual path where you unzipped the files (e.g., `/home/ubuntu/linux_distribution`).

2.  Install the service:
    ```bash
    sudo cp dahua_sync.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable dahua_sync
    sudo systemctl start dahua_sync
    ```

3.  Check the status:
    ```bash
    sudo systemctl status dahua_sync
    tail -f dahua_sync.log
    ```

## 5. Troubleshooting
*   **Library Not Found**: Ensure `LD_LIBRARY_PATH` is correctly set in the `.service` file.
*   **Database Permissions**: Ensure the user running the script has write access to `attendance_cache.db`.
*   **Network**: Ensure the Linux server can ping the Dahua device IP.
