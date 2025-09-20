import paho.mqtt.client as mqtt
import json
import os
import requests
import pandas as pd
from datetime import datetime, timedelta
from supabase import create_client, Client

# -----------------------
# Configuration
# -----------------------
broker = "eu1.cloud.thethings.network"
port = 1883
username = "bd-test-app2@ttn"
password = "NNSXS.NGFSXX4UXDX55XRIDQZS6LPR4OJXKIIGSZS56CQ.6O4WUAUHFUAHSTEYRWJX6DDO7TL2IBLC7EV2LS4EHWZOOEPCEUOA"
device_id = "lht65n-01-temp-humidity-sensor"
csv_file = "sensor_data.csv"

# --- Supabase Config ---
SUPABASE_URL = "https://omelnzdbrwfcvxbnilvp.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im9tZWxuemRicndmY3Z4Ym5pbHZwIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NTgyNzA5MzMsImV4cCI6MjA3Mzg0NjkzM30.OnFZsg-FFQDgamRBEsP_Sb9XK-fntVAIUj1WQRqSPU0"
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

print("Current working directory:", os.getcwd())

# -----------------------
# Supabase Function
# -----------------------
def save_to_supabase(records):
    """
    Saves a list of records to Supabase.
    Uses upsert to prevent duplicate entries based on the 'time' primary key.
    """
    if not records:
        print("No records to save to Supabase.")
        return
    try:
        # Use upsert() to handle conflicts on the 'time' primary key
        data, count = supabase.table("sensor_data").upsert(records).execute()
        print(f"✔ Inserted/Updated {len(records)} record(s) in Supabase.")
    except Exception as e:
        print("❌ Error inserting into Supabase:", e)

# -----------------------
# CSV Save Function
# -----------------------
def save_to_csv(records):
    """
    Saves a list of records to the local CSV file.
    Performs duplicate checking to ensure data integrity.
    """
    if not records:
        print("No records to save to CSV.")
        return
    
    df = pd.DataFrame(records)
    
    # Check if the CSV file exists
    if not os.path.exists(csv_file):
        df.to_csv(csv_file, mode="w", header=True, index=False)
        print(f"✔ Created new CSV file with {len(records)} records")
    else:
        existing_df = pd.read_csv(csv_file)
        # Use pandas to combine and remove duplicates efficiently
        combined_df = pd.concat([existing_df, df], ignore_index=True)
        combined_df.drop_duplicates(subset=["time"], keep="last", inplace=True)
        combined_df.to_csv(csv_file, index=False)
        print(f"✔ Added {len(records)} new records to {csv_file} (total: {len(combined_df)} records)")

# -----------------------
# Fetch and Process Historical Data
# -----------------------
def get_historical_sensor_data():
    """
    Fetches historical data from The Things Network and processes it
    before saving to the CSV file.
    """
    app_id = "bd-test-app2"
    api_key = password
    url = f"https://{broker}/api/v3/as/applications/{app_id}/devices/{device_id}/packages/storage/uplink_message"

    headers = {"Authorization": f"Bearer {api_key}"}
    params = {"last": "48h"}

    response = requests.get(url, headers=headers, params=params)
    print("HTTP status code:", response.status_code)

    if response.status_code == 200:
        if not response.text.strip():
            print("No historical messages available for this device.")
            return []

        processed_records = []
        for line in response.text.strip().splitlines():
            try:
                item = json.loads(line)
                result = item.get("result", {})
                decoded = result.get("uplink_message", {}).get("decoded_payload", {})
                
                if all(key in decoded for key in ["field1", "field3", "field4", "field5"]):
                    # Process and clean the record
                    timestamp_utc = result.get("received_at", "")
                    timestamp_uganda = (pd.to_datetime(timestamp_utc) + timedelta(hours=3)).isoformat()
                    
                    record = {
                        "time": timestamp_uganda,
                        "battery_voltage": decoded.get("field1"),
                        "humidity": decoded.get("field3"),
                        "motion": decoded.get("field4"),
                        "temperature": decoded.get("field5")
                    }
                    processed_records.append(record)
            except json.JSONDecodeError as e:
                print("Skipping invalid line:", e)
                continue

        if processed_records:
            print(f"Parsed {len(processed_records)} historical records.")
            save_to_csv(processed_records)
            return processed_records
        else:
            print("No valid historical records found.")
            return []
    else:
        print("Error fetching historical data:", response.status_code, response.text)
        return []

# -----------------------
# MQTT Callbacks
# -----------------------
topic = f"v3/{username}/devices/{device_id}/up"

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to TTN MQTT broker!")
        client.subscribe(topic)
    else:
        print(f"Failed to connect, return code {rc}")

def on_message(client, userdata, message):
    try:
        payload = json.loads(message.payload.decode())
        decoded = payload.get("uplink_message", {}).get("decoded_payload", {})
        
        print("Received MQTT message with fields:", list(decoded.keys()))
        
        if all(key in decoded for key in ["field1", "field3", "field4", "field5"]):
            # Process and clean the record once
            timestamp_utc = payload.get("received_at", "")
            timestamp_uganda = (pd.to_datetime(timestamp_utc) + timedelta(hours=3)).isoformat()
            
            record = {
                "time": timestamp_uganda,
                "battery_voltage": decoded.get("field1"),
                "humidity": decoded.get("field3"),
                "motion": decoded.get("field4"),
                "temperature": decoded.get("field5")
            }

            # Save to both CSV and Supabase using the identical, cleaned record
            save_to_csv([record])
            save_to_supabase([record])
        else:
            print("Missing required fields in MQTT message")
    except Exception as e:
        print("Error processing MQTT message:", e)

# -----------------------
# Main Execution
# -----------------------
if __name__ == "__main__":
    # First, fetch and save historical data to CSV
    historical_records = get_historical_sensor_data()
    # Also save historical data to Supabase
    if historical_records:
        save_to_supabase(historical_records)
    
    # Then set up MQTT client for real-time updates
    client = mqtt.Client()
    client.username_pw_set(username, password)
    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(broker, port, 60)
        client.loop_forever()
    except Exception as e:
        print("Error connecting to MQTT broker:", e)
