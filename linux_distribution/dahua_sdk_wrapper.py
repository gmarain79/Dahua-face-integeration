import os
import sys
import logging
from datetime import datetime
from NetSDK.NetSDK import NetClient
from NetSDK.SDK_Struct import (
    NET_IN_LOGIN_WITH_HIGHLEVEL_SECURITY, 
    NET_OUT_LOGIN_WITH_HIGHLEVEL_SECURITY,
    NET_TIME,
    NET_TIME_EX,
    NET_IN_FIND_RECORD_PARAM,
    NET_OUT_FIND_RECORD_PARAM,
    NET_IN_FIND_NEXT_RECORD_PARAM,
    NET_OUT_FIND_NEXT_RECORD_PARAM,
    NET_FIND_RECORD_ACCESSCTLCARDREC_CONDITION_EX,
    NET_RECORDSET_ACCESS_CTL_CARDREC,
)
from NetSDK.SDK_Enum import EM_LOGIN_SPAC_CAP_TYPE, EM_NET_RECORD_TYPE
from ctypes import sizeof, byref, cast, c_void_p, pointer

# Singleton instance of NetClient is handled by the NetSDK itself.
sdk = NetClient()

def init_sdk():
    """Initializes the Dahua NetSDK using the official library."""
    try:
        # NetSDK implementation of InitEx handles the low-level CLIENT_Init.
        # We don't necessarily need to pass a callback here if we only do synchronous queries.
        res = sdk.InitEx()
        if res:
            logging.info("Dahua Official NetSDK Initialized successfully.")
            return True
        else:
            logging.error("Failed to initialize Dahua Official NetSDK.")
            return False
    except Exception as e:
        logging.error(f"Error initializing Dahua SDK via official library: {e}")
        return False

def cleanup_sdk():
    """Cleans up the SDK resources."""
    if sdk:
        sdk.Cleanup()

def login(ip, port, user, password):
    """Log in to a Dahua device using high-level security."""
    if not sdk: return 0
    
    stuInParam = NET_IN_LOGIN_WITH_HIGHLEVEL_SECURITY()
    stuInParam.dwSize = sizeof(NET_IN_LOGIN_WITH_HIGHLEVEL_SECURITY)
    stuInParam.szIP = ip.encode()
    stuInParam.nPort = port
    stuInParam.szUserName = user.encode()
    stuInParam.szPassword = password.encode()
    stuInParam.emSpecCap = EM_LOGIN_SPAC_CAP_TYPE.TCP 
    
    stuOutParam = NET_OUT_LOGIN_WITH_HIGHLEVEL_SECURITY()
    stuOutParam.dwSize = sizeof(NET_OUT_LOGIN_WITH_HIGHLEVEL_SECURITY)
    
    login_id, device_info, error_msg = sdk.LoginWithHighLevelSecurity(stuInParam, stuOutParam)
    
    if login_id == 0:
        logging.error(f"Login failed for {ip}. Error: {error_msg}")
        return 0
        
    logging.debug(f"Successfully logged into {ip} (ID: {login_id})")
    return login_id

def get_device_time(device_config):
    """Retrieves the current time from the Dahua device."""
    if not sdk: 
        if not init_sdk(): return None

    ip = device_config['ip']
    port = device_config.get('port', 37777)
    user = device_config['username']
    pwd = device_config['password']
    
    login_id = login(ip, port, user, pwd)
    if login_id == 0: return None

    try:
        stTime = NET_TIME_EX()
        if sdk.QueryDeviceTimeEx(login_id, stTime, 3000):
            return f"{stTime.dwYear}-{stTime.dwMonth:02d}-{stTime.dwDay:02d} {stTime.dwHour:02d}:{stTime.dwMinute:02d}:{stTime.dwSecond:02d}"
    except Exception as e:
        logging.error(f"[{ip}] Failed to get device time: {e}")
    finally:
        logout(login_id)
    return None

def logout(login_id):
    """Log out from the device."""
    if sdk and login_id != 0:
        sdk.Logout(login_id)

def fetch_logs(device_config, start_time, end_time):
    """
    Fetch attendance logs using the official Dahua NetSDK methods.
    Returns a list of dictionaries with 'UserID', 'Time', and 'Type'.
    """
    if not sdk: 
        if not init_sdk():
            return []

    ip = device_config['ip']
    port = device_config.get('port', 37777)
    user = device_config['username']
    pwd = device_config['password']
    
    login_id = login(ip, port, user, pwd)
    if login_id == 0:
        return None  # Return None to indicate connection failure
        
    logs = []
    find_handle = 0
    
    try:
        # 1. Prepare the search condition (Using EX version for better compatibility)
        condition = NET_FIND_RECORD_ACCESSCTLCARDREC_CONDITION_EX()
        condition.dwSize = sizeof(NET_FIND_RECORD_ACCESSCTLCARDREC_CONDITION_EX)
        condition.bTimeEnable = True
        condition.stStartTime = NET_TIME(
            dwYear=start_time.year, dwMonth=start_time.month, dwDay=start_time.day,
            dwHour=start_time.hour, dwMinute=start_time.minute, dwSecond=start_time.second
        )
        condition.stEndTime = NET_TIME(
            dwYear=end_time.year, dwMonth=end_time.month, dwDay=end_time.day,
            dwHour=end_time.hour, dwMinute=end_time.minute, dwSecond=end_time.second
        )
        
        # 2. Prepare FindRecord input parameters
        in_param = NET_IN_FIND_RECORD_PARAM()
        in_param.dwSize = sizeof(NET_IN_FIND_RECORD_PARAM)
        # Try Record Type 16 (EX) first, fallback to 6 if needed in a more advanced implementation
        in_param.emType = EM_NET_RECORD_TYPE.ACCESSCTLCARDREC_EX
        in_param.pQueryCondition = cast(pointer(condition), c_void_p)
        
        # 3. Prepare FindRecord output parameters
        out_param = NET_OUT_FIND_RECORD_PARAM()
        out_param.dwSize = sizeof(NET_OUT_FIND_RECORD_PARAM)
        
        # 4. Start the search
        if sdk.FindRecord(login_id, in_param, out_param, 5000):
            find_handle = out_param.lFindeHandle
            logging.debug(f"[{ip}] Search handle created: {find_handle}")
            
            # 5. Fetch records in blocks of 10
            while True:
                in_next = NET_IN_FIND_NEXT_RECORD_PARAM()
                in_next.dwSize = sizeof(NET_IN_FIND_NEXT_RECORD_PARAM)
                in_next.lFindeHandle = find_handle
                in_next.nFileCount = 10
                
                # Allocate buffer and INITIALIZE dwSize for each record element
                RecordArray = NET_RECORDSET_ACCESS_CTL_CARDREC * 10
                records = RecordArray()
                for i in range(10):
                    records[i].dwSize = sizeof(NET_RECORDSET_ACCESS_CTL_CARDREC)
                
                out_next = NET_OUT_FIND_NEXT_RECORD_PARAM()
                out_next.dwSize = sizeof(NET_OUT_FIND_NEXT_RECORD_PARAM)
                out_next.nMaxRecordNum = 10
                out_next.pRecordList = cast(records, c_void_p)
                
                if sdk.FindNextRecord(in_next, out_next, 5000):
                    count = out_next.nRetRecordNum
                    if count <= 0:
                        break 
                        
                    for i in range(count):
                        rec = records[i]
                        # Official struct uses szUserID and szCardNo
                        uid = rec.szUserID.decode('utf-8', errors='ignore').strip().strip('\x00')
                        if not uid:
                            uid = rec.szCardNo.decode('utf-8', errors='ignore').strip().strip('\x00')
                        
                        ts = rec.stuTime
                        ts_str = f"{ts.dwYear}-{ts.dwMonth:02d}-{ts.dwDay:02d} {ts.dwHour:02d}:{ts.dwMinute:02d}:{ts.dwSecond:02d}"
                        
                        if uid:
                            logs.append({'UserID': uid, 'Time': ts_str, 'Type': 'Record'})
                    
                    if count < 10:
                        break
                else:
                    logging.error(f"[{ip}] FindNextRecord failed. Error: {sdk.GetLastErrorMessage()}")
                    break
        else:
            err = sdk.GetLastError()
            # Handle No Record Found gracefully (SDK error 1147 or system error 0x80000004)
            if err == 1147 or err == 0x80000004 or err == -2147483644:
                logging.info(f"[{ip}] No records found for the specified period.")
            else:
                logging.warning(f"[{ip}] FindRecord FAILED. Error: {sdk.GetLastErrorMessage()} (Code: {err})")

    except Exception as e:
        logging.error(f"[{ip}] SDK Exception during fetch_logs: {e}")
        import traceback
        logging.error(traceback.format_exc())
        
    finally:
        if find_handle != 0:
            sdk.FindRecordClose(find_handle)
        logout(login_id)
        
    return logs
