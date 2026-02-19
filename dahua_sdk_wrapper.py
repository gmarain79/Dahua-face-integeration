import ctypes
import os
import sys
import time
from datetime import datetime
import logging

# Define constants
NET_RECORD_ACCESSCTLCARDREC = 23 # Common record type

# --- Core Structs ---

class NET_IN_LOGIN_WITH_HIGHLEVEL_SECURITY(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("szIP", ctypes.c_char * 64),
        ("nPort", ctypes.c_int32),
        ("szUserName", ctypes.c_char * 64),
        ("szPassword", ctypes.c_char * 64),
        ("nSpecCap", ctypes.c_int32),
        ("reserved", ctypes.c_byte * 16),
    ]

class NET_OUT_LOGIN_WITH_HIGHLEVEL_SECURITY(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("nDeviceInfo", ctypes.c_void_p), # Pointer to NET_DEVICEINFO_Ex
        ("nError", ctypes.c_int32),
        ("reserved", ctypes.c_byte * 24),
    ]

# --- Structs for Access Control Record ---

class NET_TIME(ctypes.Structure):
    _fields_ = [
        ("dwYear", ctypes.c_uint32),
        ("dwMonth", ctypes.c_uint32),
        ("dwDay", ctypes.c_uint32),
        ("dwHour", ctypes.c_uint32),
        ("dwMinute", ctypes.c_uint32),
        ("dwSecond", ctypes.c_uint32),
    ]
    def __str__(self):
        return f"{self.dwYear}-{self.dwMonth:02d}-{self.dwDay:02d} {self.dwHour:02d}:{self.dwMinute:02d}:{self.dwSecond:02d}"

class NET_IN_FIND_RECORD(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("nType", ctypes.c_int32), # 0: generic, 23: AccessControlCardRec
        ("pStuStartTime", ctypes.POINTER(NET_TIME)),
        ("pStuEndTime", ctypes.POINTER(NET_TIME)),
        ("reserved", ctypes.c_byte * 24), # Simplification
    ]

class NET_OUT_FIND_RECORD(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("lFindHandle", ctypes.c_long),
        ("reserved", ctypes.c_byte * 24),
    ]

class NET_IN_FIND_NEXT_RECORD(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("lFindHandle", ctypes.c_long),
        ("nFileCount", ctypes.c_int32),
        ("reserved", ctypes.c_byte * 24),
    ]

class NET_OUT_FIND_NEXT_RECORD(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("pRecordList", ctypes.c_void_p), # List of pointer to records
        ("nRecordCount", ctypes.c_int32),
        ("reserved", ctypes.c_byte * 24),
    ]

# This is a guestimate of the record structure based on common SDK versions
# For production, exact struct alignment is critical. 
class NET_RECORDSET_ACCESS_CTL_CARDREC(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("nPort", ctypes.c_int),
        ("bStatus", ctypes.c_int),
        ("stuTime", NET_TIME),
        ("szCardNo", ctypes.c_char * 32),
        ("szUserID", ctypes.c_char * 32),
        ("szName", ctypes.c_char * 64),
        ("nDoor", ctypes.c_int),
        ("nMethod", ctypes.c_int), # 1: Pwd, 2: Card, 3: Finger, 4: Face, etc
        ("reserved", ctypes.c_byte * 128), 
    ]

# --- Core Functions ---

# Global SDK handle
sdk = None

def init_sdk():
    global sdk
    try:
        # User must place dhnetsdk.dll (and dependencies) in the same folder or system path
        dll_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dhnetsdk.dll")
        if not os.path.exists(dll_path):
             logging.warning("SDK DLL not found. Backfill feature disabled.")
             return False
             
        # Add current directory to DLL search path for dependencies like Infra.dll
        os.add_dll_directory(os.path.dirname(os.path.abspath(__file__)))
             
        sdk = ctypes.windll.LoadLibrary(dll_path)
        
        # Initialize SDK
        init_res = sdk.CLIENT_Init(None, 0)
        if not init_res:
            logging.error("Failed to initialize SDK.")
            return False
            
        logging.info("Dahua NetSDK Initialized.")
        return True
    except Exception as e:
        logging.error(f"Error loading SDK: {e}")
        return False

def cleanup_sdk():
    if sdk:
        sdk.CLIENT_Cleanup()

def login(ip, port, user, password):
    if not sdk: return 0
    
    st_in = NET_IN_LOGIN_WITH_HIGHLEVEL_SECURITY()
    st_in.dwSize = ctypes.sizeof(NET_IN_LOGIN_WITH_HIGHLEVEL_SECURITY)
    st_in.szIP = ip.encode('utf-8')
    st_in.nPort = port
    st_in.szUserName = user.encode('utf-8')
    st_in.szPassword = password.encode('utf-8')
    
    st_out = NET_OUT_LOGIN_WITH_HIGHLEVEL_SECURITY()
    st_out.dwSize = ctypes.sizeof(NET_OUT_LOGIN_WITH_HIGHLEVEL_SECURITY)
    
    # We use pointer to structures
    login_handle = sdk.CLIENT_LoginWithHighLevelSecurity(ctypes.byref(st_in), ctypes.byref(st_out))
    
    if login_handle == 0:
        logging.error(f"Login failed for {ip}")
        return 0
        
    return login_handle

def logout(login_handle):
    if sdk and login_handle > 0:
        sdk.CLIENT_Logout(login_handle)

def fetch_logs(device_config, start_time, end_time):
    """
    Fetch logs using SDK CLIENT_FindRecord.
    """
    if not sdk: return []

    ip = device_config['ip']
    port = device_config.get('port', 37777)
    user = device_config['username']
    pwd = device_config['password']
    
    login_id = login(ip, port, user, pwd)
    if login_id == 0:
        return []
        
    logs = []
    find_handle = 0
    
    try:
        # 1. Start Find
        st_in = NET_IN_FIND_RECORD()
        st_in.dwSize = ctypes.sizeof(NET_IN_FIND_RECORD)
        st_in.nType = NET_RECORD_ACCESSCTLCARDREC
        
        st_in.pStuStartTime = ctypes.pointer(NET_TIME(start_time.year, start_time.month, start_time.day, start_time.hour, start_time.minute, start_time.second))
        st_in.pStuEndTime = ctypes.pointer(NET_TIME(end_time.year, end_time.month, end_time.day, end_time.hour, end_time.minute, end_time.second))
        
        st_out = NET_OUT_FIND_RECORD()
        st_out.dwSize = ctypes.sizeof(NET_OUT_FIND_RECORD)

        curr_sdk_func = getattr(sdk, 'CLIENT_FindRecord', None)
        if not curr_sdk_func:
            logging.error("CLIENT_FindRecord not found in DLL")
            return []

        # FindRecord(lLoginID, pInParam, pOutParam, nWaitTime)
        result = curr_sdk_func(login_id, ctypes.byref(st_in), ctypes.byref(st_out), 5000)
        
        if not result:
            logging.warning(f"[{ip}] FindRecord failed.")
            return []
            
        find_handle = st_out.lFindHandle
        logging.info(f"[{ip}] Search started. Handle: {find_handle}")

        # 2. Loop Find Next
        # We fetch 10 records at a time
        while True:
            st_in_next = NET_IN_FIND_NEXT_RECORD()
            st_in_next.dwSize = ctypes.sizeof(NET_IN_FIND_NEXT_RECORD)
            st_in_next.lFindHandle = find_handle
            st_in_next.nFileCount = 10 
            
            st_out_next = NET_OUT_FIND_NEXT_RECORD()
            st_out_next.dwSize = ctypes.sizeof(NET_OUT_FIND_NEXT_RECORD)
            
            # Allocate buffer for records
            RecordArray = NET_RECORDSET_ACCESS_CTL_CARDREC * 10
            records = RecordArray()
            
            st_out_next.pRecordList = ctypes.cast(records, ctypes.c_void_p)
            st_out_next.nRecordCount = 0

            next_func = getattr(sdk, 'CLIENT_FindNextRecord', None)
            if not next_func: break
            
            res_next = next_func(ctypes.byref(st_in_next), ctypes.byref(st_out_next), 5000)
            
            if not res_next:
                break
                
            count = st_out_next.nRecordCount
            if count <= 0:
                break
                
            for i in range(count):
                rec = records[i]
                uid = rec.szUserID.decode('utf-8', errors='ignore').strip().strip('\x00')
                if not uid:
                    uid = rec.szCardNo.decode('utf-8', errors='ignore').strip().strip('\x00')
                    
                ts = rec.stuTime
                ts_str = f"{ts.dwYear}-{ts.dwMonth:02d}-{ts.dwDay:02d} {ts.dwHour:02d}:{ts.dwMinute:02d}:{ts.dwSecond:02d}"
                
                if uid:
                    logs.append({
                        'UserID': uid,
                        'Time': ts_str,
                        'Type': 'Unknown' 
                    })

    except Exception as e:
        logging.error(f"[{ip}] SDK Fetch Error: {e}")
        
    finally:
        if find_handle != 0:
            sdk.CLIENT_StopFindRecord(find_handle)
        logout(login_id)
        
    return logs
