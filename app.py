import streamlit as st
import pandas as pd
import joblib # Required to load your machine learning model
import os 
from supabase.client import create_client, Client 
from sklearn.linear_model import LinearRegression # Used for type hinting and clarity

# --- Supabase Configuration ---
SUPABASE_URL = "https://omelnzdbrwfcvxbnilvp.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im9tZWxuemRicndmY3Z4Ym5pbHZwIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NTgyNzA5MzMsImV4cCI6MjA3Mzg0NjkzM30.OnFZsg-FFQDgamRBEsP_Sb9XK-fntVAIUj1WQRqSPU0"
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


# --- Dashboard UI (MUST be the first Streamlit command!) ---
st.set_page_config(page_title="IoT Environmental Dashboard", layout="wide")

st.title("🏡 IoT Environmental Monitoring")
st.markdown("Real-time and historical data from your sensor.")


# --- Model Loading and Caching (Moved BELOW st.set_page_config) ---
MODEL_PATH = "smart_Environment_model.h5"

@st.cache_resource
def load_model(path):
    """Loads the pre-trained joblib model from disk."""
    if not os.path.exists(path):
        st.error(f"Prediction Model not found: {path}. Please ensure '{path}' is in your repository root.")
        return None
    try:
        # Load the Linear Regression model
        return joblib.load(path)
    except Exception as e:
        st.error(f"Error loading prediction model: {e}")
        return None

# Load the model resource once
model: LinearRegression = load_model(MODEL_PATH)


# Add a refresh button to invalidate the cache
if st.button("🔄 Refresh Data"):
    st.cache_data.clear()
    #st.success("Data cache cleared. Please click again to reload fresh data.")
    st.rerun() # Use rerun to force a fresh script execution

@st.cache_data(ttl=60) # Cache data for 60 seconds
def fetch_data():
    """Fetches all sensor data from the Supabase table."""
    try:
        # Fetching records to show a good trend
        # Limit to 500 records for performance on larger datasets
        response = supabase.table("sensor_data").select("*").order("time", desc=True).limit(500).execute()
        df = pd.DataFrame(response.data)
        
        if not df.empty:
            df["time"] = pd.to_datetime(df["time"], utc=True)
            # Re-sort to display charts chronologically
            df = df.sort_values("time", ascending=True).reset_index(drop=True) 
            return df
        return pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching data: {e}")
        return pd.DataFrame()

# Fetch the data
df = fetch_data()

if not df.empty:
    
    # Get the latest record for metrics
    last_record = df.iloc[-1]
    
    # --- Key Metrics at a Glance ---
    st.subheader("Current Status")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="🌡️ Temperature",
            value=f"{last_record['temperature']} °C",
            delta_color="off"
        )
    with col2:
        st.metric(
            label="💧 Humidity",
            value=f"{last_record['humidity']} %",
            delta_color="off"
        )
    with col3:
        st.metric(
            label="🔋 Battery Voltage",
            value=f"{last_record['battery_voltage']} V",
            delta_color="off"
        )
    with col4:
        st.metric(
            label="🚶 Motion (Raw Sensor)",
            # Assuming 'motion' is a boolean or can be evaluated as one (0/1 or True/False)
            value="Detected" if last_record['motion'] else "No Motion",
            delta_color="off"
        )
    
    st.markdown("---")
    
    # --- Prediction from the Model ---
    st.subheader("ML Model Prediction")
    if model is not None:
        try:
            # Prepare the input for the model
            # The model expects a 2D array: [[temperature, humidity]]
            input_data = pd.DataFrame({
                "temperature": [last_record["temperature"]],
                "humidity": [last_record["humidity"]]
            })
            
            # Make the prediction (output is an array, we take the first element)
            predicted_motion = model.predict(input_data)[0]
            
            # Define status based on a prediction threshold (e.g., if the score is > 0.5)
            # You might need to adjust this threshold based on your model's output
            prediction_status = "High Activity Risk" if predicted_motion > 0.5 else "Low Activity Risk"
            
            st.metric(
                label="Predicted Activity Risk", 
                value=prediction_status
            )
            st.markdown(f"**Predicted raw motion score:** `{predicted_motion:.2f}`")

            # NOTE: If you want to chart the prediction, you would need to calculate this 
            # for all 500 rows in the DataFrame and add it as a new column before charting.
            
        except Exception as e:
            st.warning(f"Could not generate prediction: Model prediction failed. Error: {e}")
    else:
        st.info("Prediction model not active or failed to load. Check the console for model file errors.")

    st.markdown("---")
    
    # --- Trend Charts ---
    st.subheader("Historical Trends")
    
    # We will chart temperature and humidity
    trend_cols = ["temperature", "humidity"]
    
    # Note: We are not charting predicted_motion by default unless the full trend is calculated
    # If the user wants to see the trend of the *actual* raw motion sensor:
    # trend_cols.append("motion") 
    
    tab1, tab2 = st.tabs(["Temperature & Humidity", "Battery Voltage"])
    
    with tab1:
        st.line_chart(df.set_index("time")[trend_cols])
        
    with tab2:
        st.line_chart(df.set_index("time")[["battery_voltage"]])
        
    st.markdown("---")
    
    # --- Raw Data Table ---
    st.subheader("Recent Data")
    st.dataframe(df.tail(25).sort_values("time", ascending=False))

else:
    st.warning("No data found in the `sensor_data` table. Please ensure your device is sending data to Supabase.")
