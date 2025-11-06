import os
import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
import joblib
import requests
from requests.exceptions import RequestException
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier
from sklearn.metrics import accuracy_score
from functools import lru_cache
from datetime import datetime
import logging
from dotenv import load_dotenv
from pydantic import BaseModel, validator
import json
import warnings

# Suppress warnings
warnings.filterwarnings('ignore')

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO,
                   format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Initialize Flask app
# Configure Flask to serve static files from project root and also use
# the project root as the Jinja2 template folder so index.html is found.
app = Flask(__name__, static_folder='.', template_folder='.')
CORS(app)

# Constants
MODEL_PATH = 'models/traffic_model.pkl'
ENCODERS_PATH = 'models/encoders.pkl'
# The dataset file in the repository is named 'Banglore_traffic_Dataset.csv'
# (note spelling/casing). Point DATASET_PATH to the actual filename so
# initialization/training can find it.
DATASET_PATH = 'Banglore_traffic_Dataset.csv'

# Traffic level mapping
TRAFFIC_LEVELS = {
    0: "Light",
    1: "Moderate",
    2: "Heavy",
    3: "Severe"
}

# Input validation model
class PredictionInput(BaseModel):
    date: str
    time: str
    start_location: str
    end_location: str
    weather: str = "Normal"
    event: bool = False
    
    @validator('date')
    def validate_date(cls, v):
        try:
            datetime.strptime(v, '%Y-%m-%d')
            return v
        except ValueError:
            raise ValueError('Date must be in YYYY-MM-DD format')
    
    @validator('time')
    def validate_time(cls, v):
        try:
            datetime.strptime(v, '%H:%M')
            return v
        except ValueError:
            raise ValueError('Time must be in HH:MM format')

# Feature engineering functions
def extract_time_features(df):
    """Extract time-based features from datetime columns"""
    # Convert date and time to datetime
    df['datetime'] = pd.to_datetime(df['date'] + ' ' + df['time'])
    
    # Extract time features
    df['hour'] = df['datetime'].dt.hour
    df['day_of_week'] = df['datetime'].dt.dayofweek
    df['month'] = df['datetime'].dt.month
    df['is_weekend'] = df['day_of_week'].apply(lambda x: 1 if x >= 5 else 0)
    
    # Define peak hours (morning: 8-10, evening: 17-19)
    df['is_peak_hour'] = df['hour'].apply(lambda x: 1 if (8 <= x <= 10) or (17 <= x <= 19) else 0)
    
    return df

def encode_weather(df):
    """Encode weather severity"""
    # Accept a wider set of weather descriptions from the dataset and
    # map them into the severity buckets used by the model.
    weather_severity = {
        'Normal': 0,
        'Clear': 0,
        'Cloudy': 1,
        'Overcast': 1,
        'Fog': 1,
        'Windy': 1,
        'Rain': 2,
        'Rainy': 2,
        'Thunderstorm': 3,
        'Storm': 3
    }
    df['weather_severity'] = df['weather'].map(lambda w: weather_severity.get(w, 0))
    return df


def transform_bangalore_dataset(df):
    """Transform the original Bangalore dataset to the minimal schema
    expected by the training/prediction code.

    Expected columns produced:
      - date (YYYY-MM-DD)
      - time (HH:MM)  -> synthesized as '08:00' if not present
      - start_location
      - end_location
      - weather
      - event (0/1)
      - traffic_level (0..3)
    """
    # Work on a copy
    df = df.copy()

    # Normalize column names to make matching robust
    cols = {c.strip(): c for c in df.columns}

    # Date
    if 'Date' in cols:
        df['date'] = pd.to_datetime(df[cols['Date']]).dt.strftime('%Y-%m-%d')
    else:
        # Fallback to today if missing
        df['date'] = pd.Timestamp.today().strftime('%Y-%m-%d')

    # Time - dataset doesn't contain a time column, synthesize varied times
    # so the model can learn time-of-day patterns instead of a single constant.
    np.random.seed(42)
    hours = np.random.randint(0, 24, size=len(df))
    minutes = np.random.choice([0, 30], size=len(df))
    df['time'] = [f"{h:02d}:{m:02d}" for h, m in zip(hours, minutes)]

    # Start / End locations - use Area Name and Road/Intersection Name
    if 'Area Name' in cols:
        df['start_location'] = df[cols['Area Name']].astype(str)
    else:
        df['start_location'] = 'Unknown'

    if 'Road/Intersection Name' in cols:
        df['end_location'] = df[cols['Road/Intersection Name']].astype(str)
    else:
        df['end_location'] = df['start_location']

    # Weather
    if 'Weather Conditions' in cols:
        df['weather'] = df[cols['Weather Conditions']].astype(str)
    else:
        df['weather'] = 'Clear'

    # Event - map Roadwork and Construction Activity to boolean
    if 'Roadwork and Construction Activity' in cols:
        df['event'] = df[cols['Roadwork and Construction Activity']].astype(str).str.lower().map(lambda v: 1 if v in ['yes', 'true', '1'] else 0)
    else:
        df['event'] = 0

    # Traffic level - derive from 'Congestion Level' if available, else use Traffic Volume
    if 'Congestion Level' in cols:
        # Congestion Level appears to be percent-like (0-100). Bin into 4 classes.
        congestion = pd.to_numeric(df[cols['Congestion Level']], errors='coerce').fillna(0)
        df['traffic_level'] = pd.cut(congestion, bins=[-1, 30, 60, 85, 10000], labels=[0,1,2,3]).astype(int)
    elif 'Traffic Volume' in cols:
        vol = pd.to_numeric(df[cols['Traffic Volume']], errors='coerce').fillna(0)
        # Simple volume-based bins (tunable)
        df['traffic_level'] = pd.cut(vol, bins=[-1,5000,25000,50000,100000000], labels=[0,1,2,3]).astype(int)
    else:
        df['traffic_level'] = 1

    # Return only the columns our pipeline expects
    return df[['date','time','start_location','end_location','weather','event','traffic_level']]

def calculate_distance(df):
    """Calculate approximate distance between locations"""
    # This is a simplified version - in production, use actual geo-coordinates
    # For this demo, we'll create a synthetic distance feature
    location_pairs = df['start_location'] + '-' + df['end_location']
    unique_pairs = location_pairs.unique()
    
    # Create a synthetic distance mapping
    np.random.seed(42)
    distance_map = {pair: np.random.uniform(5, 30) for pair in unique_pairs}
    
    df['distance'] = location_pairs.map(distance_map)
    return df

# Model training function
def train_model(df):
    """Train the traffic prediction model"""
    logger.info("Starting model training...")
    
    # Feature engineering
    df = extract_time_features(df)
    df = encode_weather(df)
    df = calculate_distance(df)

    # Build a deterministic distance_map the same way calculate_distance did
    # so we can reuse it at prediction time for new inputs.
    location_pairs = (df['start_location'] + '-' + df['end_location']).unique()
    np.random.seed(42)
    distance_map = {pair: float(np.random.uniform(5, 30)) for pair in location_pairs}
    # Ensure df.distance matches the map (calculate_distance already did this,
    # but set explicitly to be safe)
    df['distance'] = (df['start_location'] + '-' + df['end_location']).map(distance_map)
    
    # Define features and target
    X = df[['hour', 'day_of_week', 'month', 'is_weekend', 'is_peak_hour', 
            'weather_severity', 'event', 'distance']]
    y = df['traffic_level']
    
    # Split data
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    # Define preprocessing
    numeric_features = ['hour', 'day_of_week', 'month', 'is_weekend', 'is_peak_hour', 
                        'weather_severity', 'event', 'distance']
    categorical_features = []
    
    numeric_transformer = StandardScaler()
    categorical_transformer = OneHotEncoder(handle_unknown='ignore')
    
    preprocessor = ColumnTransformer(
        transformers=[
            ('num', numeric_transformer, numeric_features),
            ('cat', categorical_transformer, categorical_features)
        ])
    
    # Define models for ensemble
    rf = RandomForestClassifier(n_estimators=100, random_state=42)
    gb = GradientBoostingClassifier(n_estimators=100, random_state=42)
    xgb = XGBClassifier(n_estimators=100, random_state=42)
    
    # Train models
    models = {
        'rf': Pipeline([('preprocessor', preprocessor), ('classifier', rf)]),
        'gb': Pipeline([('preprocessor', preprocessor), ('classifier', gb)]),
        'xgb': Pipeline([('preprocessor', preprocessor), ('classifier', xgb)])
    }
    
    for name, model in models.items():
        model.fit(X_train, y_train)
        y_pred = model.predict(X_test)
        accuracy = accuracy_score(y_test, y_pred)
        logger.info(f"{name} model accuracy: {accuracy:.4f}")
    
    # Save the best model (for simplicity, we'll use RandomForest)
    best_model = models['rf']
    joblib.dump(best_model, MODEL_PATH)
    
    # Save encoders for preprocessing new data
    encoders = {
        'preprocessor': preprocessor,
        'location_pairs': df['start_location'] + '-' + df['end_location'],
        'distance_map': distance_map
    }
    joblib.dump(encoders, ENCODERS_PATH)
    
    logger.info("Model training completed and saved.")
    return best_model, encoders

# Prediction function
@lru_cache(maxsize=128)
def predict_traffic(date, time, start_location, end_location, weather="Normal", event=False):
    """Predict traffic level for given inputs"""
    try:
        # Load model and encoders
        if not os.path.exists(MODEL_PATH) or not os.path.exists(ENCODERS_PATH):
            logger.error("Model or encoders not found. Please train the model first.")
            return {"error": "Model not trained yet"}
        
        model = joblib.load(MODEL_PATH)
        encoders = joblib.load(ENCODERS_PATH)
        
        # Create a dataframe with input data
        input_data = pd.DataFrame({
            'date': [date],
            'time': [time],
            'start_location': [start_location],
            'end_location': [end_location],
            'weather': [weather],
            'event': [1 if event else 0]
        })
        
        # Apply feature engineering
        input_data = extract_time_features(input_data)
        input_data = encode_weather(input_data)
        
        # Calculate distance using saved distance_map if available
        location_pair = start_location + '-' + end_location
        distance_map = encoders.get('distance_map', {})
        if location_pair in distance_map:
            input_data['distance'] = distance_map[location_pair]
        else:
            # If we don't have the pair, assign a default or a sampled value
            input_data['distance'] = float(np.random.uniform(8, 20))
        
        # Select features for prediction
        features = input_data[['hour', 'day_of_week', 'month', 'is_weekend', 'is_peak_hour', 
                              'weather_severity', 'event', 'distance']]
        
        # Make prediction
        prediction = model.predict(features)[0]
        # Some classifiers may not implement predict_proba; guard against that
        try:
            prediction_proba = model.predict_proba(features)[0]
        except Exception:
            prediction_proba = None

        # Normalize numeric prediction
        try:
            pred_code = int(prediction)
        except Exception:
            # If prediction cannot be cast to int, default to 1 (Moderate)
            pred_code = 1

        # Map numeric code to human-readable label. If the model was trained
        # with unexpected label values, provide a fallback mapping based on
        # numeric ranges so we still return a sensible label.
        if pred_code in TRAFFIC_LEVELS:
            traffic_level = TRAFFIC_LEVELS[pred_code]
        else:
            # Fallback: interpret the numeric value as a percentage-like score
            # and bucket into traffic levels.
            if pred_code <= 25:
                traffic_level = TRAFFIC_LEVELS[0]
                pred_code = 0
            elif pred_code <= 50:
                traffic_level = TRAFFIC_LEVELS[1]
                pred_code = 1
            elif pred_code <= 75:
                traffic_level = TRAFFIC_LEVELS[2]
                pred_code = 2
            else:
                traffic_level = TRAFFIC_LEVELS[3]
                pred_code = 3

        # Confidence (percentage) derived from predict_proba when available
        confidence = float(max(prediction_proba) * 100) if prediction_proba is not None else 0.0

        # Generate explanation
        explanation = generate_explanation(input_data, pred_code)

        # Log detailed prediction info for debugging
        logger.info(f"Prediction raw: {prediction}, pred_code: {pred_code}, proba: {prediction_proba}")

        return {
            "traffic_level": traffic_level,
            "traffic_code": pred_code,
            "confidence": confidence,
            "explanation": explanation,
            "raw_proba": prediction_proba.tolist() if prediction_proba is not None else None,
            "factors": {
                "time_factor": "high" if input_data['is_peak_hour'][0] == 1 else "low",
                "weather_factor": "high" if input_data['weather_severity'][0] > 1 else "low",
                "day_factor": "high" if input_data['is_weekend'][0] == 1 else "medium",
                "event_factor": "high" if event else "low"
            }
        }
    
    except Exception as e:
        logger.error(f"Prediction error: {str(e)}")
        return {"error": str(e)}

def generate_explanation(data, prediction):
    """Generate human-readable explanation for prediction"""
    hour = data['hour'][0]
    is_weekend = data['is_weekend'][0]
    is_peak = data['is_peak_hour'][0]
    weather = data['weather'][0]
    event = data['event'][0]
    
    traffic_level = TRAFFIC_LEVELS[prediction]
    
    explanation = f"Traffic is predicted to be {traffic_level}. "
    
    if is_peak == 1:
        explanation += "This is during peak hours which typically sees higher traffic. "
    
    if is_weekend == 1:
        explanation += "Weekend traffic patterns differ from weekdays. "
    
    if weather != "Normal":
        explanation += f"{weather} weather conditions can impact traffic flow. "
    
    if event == 1:
        explanation += "Local events are contributing to increased traffic density. "
    
    return explanation

# Routes
@app.route('/')
def index():
    # Read Google Maps API key from environment and pass to template
    google_maps_api_key = os.getenv('GOOGLE_MAPS_API_KEY')
    
    # Log the status of the API key (but not the key itself)
    if not google_maps_api_key:
        logger.error("Google Maps API key is not set in environment variables")
        return "Error: Google Maps API key is not configured. Please set the GOOGLE_MAPS_API_KEY environment variable.", 500
    else:
        logger.info("Google Maps API key is properly configured")
    
    return render_template('index.html', google_maps_api_key=google_maps_api_key)
@app.route('/api/predict', methods=['POST'])
def api_predict():
    try:
        # Validate input
        data = request.get_json()
        input_model = PredictionInput(**data)
        
        # Make prediction
        result = predict_traffic(
            input_model.date,
            input_model.time,
            input_model.start_location,
            input_model.end_location,
            input_model.weather,
            input_model.event
        )
        
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"API error: {str(e)}")
        return jsonify({"error": str(e)}), 400

@app.route('/api/locations', methods=['GET'])
def get_locations():
    try:
        # Load dataset to extract unique locations
        df = pd.read_csv(DATASET_PATH)

        # If the dataset doesn't already have the minimal columns our
        # frontend expects, transform it to the normalized schema.
        if 'start_location' not in df.columns or 'end_location' not in df.columns:
            try:
                df = transform_bangalore_dataset(df)
            except Exception as e:
                logger.error(f"Dataset transform failed in get_locations: {e}")
                return jsonify({"error": "Failed to transform dataset for locations."}), 500

        start_locations = df['start_location'].unique().tolist()
        end_locations = df['end_location'].unique().tolist()
        
        # Combine and deduplicate
        all_locations = list(set(start_locations + end_locations))
        all_locations.sort()
        
        return jsonify({"locations": all_locations})
    
    except Exception as e:
        logger.error(f"Error fetching locations: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route('/<path:path>')
def serve_static(path):
    # Serve files from project root (css, js, etc.). This catch-all is
    # intentionally placed after API routes so it doesn't intercept them.
    return send_from_directory('.', path)

# Initialize model on startup
def initialize():
    try:
        # Check if dataset exists
        if not os.path.exists(DATASET_PATH):
            logger.warning(f"Dataset not found at {DATASET_PATH}. Model training will be skipped.")
            return
        
        # Check if model already exists
        if os.path.exists(MODEL_PATH) and os.path.exists(ENCODERS_PATH):
            logger.info("Model already trained. Skipping training.")
            return
        
        # Load dataset
        logger.info(f"Loading dataset from {DATASET_PATH}")
        df = pd.read_csv(DATASET_PATH)

        # Transform dataset to the schema expected by training pipeline
        try:
            df_transformed = transform_bangalore_dataset(df)
        except Exception as e:
            logger.error(f"Dataset transformation error: {str(e)}")
            raise

        # Train model
        train_model(df_transformed)
        
    except Exception as e:
        logger.error(f"Initialization error: {str(e)}")


def download_models_if_missing():
    """Download model artifacts into the `models/` directory if they are missing.

    Uses streaming download and logs progress. This is intentionally conservative
    (doesn't overwrite existing files).
    """
    links = {
        # These are the direct-download style Google Drive URLs provided earlier.
        'traffic_model.pkl': 'https://drive.google.com/uc?id=1EAR0T2i_FBzH9U74cKdEW5H6UFiuKRqr',
        'model.joblib': 'https://drive.google.com/uc?id=1M_-fzJLKwWKFnixLjOnbraC3dxfoAh6v'
    }

    os.makedirs('models', exist_ok=True)

    for fname, url in links.items():
        path = os.path.join('models', fname)
        if os.path.exists(path):
            logger.info(f"Model file already exists, skipping download: {fname}")
            continue

        logger.info(f"Attempting to download {fname} from {url}")
        try:
            with requests.get(url, stream=True, timeout=30) as r:
                r.raise_for_status()
                with open(path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
            logger.info(f"Downloaded {fname} to {path}")
        except RequestException as e:
            logger.error(f"Failed to download {fname} from {url}: {e}")
            # If download fails, remove partial file if present
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass

    # Quick integrity check for the primary expected model
    primary = MODEL_PATH
    if os.path.exists(primary):
        try:
            joblib.load(primary)
            logger.info(f"Verified model can be loaded: {primary}")
        except Exception as e:
            logger.error(f"Downloaded model exists but failed to load: {e}")
    else:
        logger.warning(f"Primary model not present after download attempts: {primary}")

if __name__ == '__main__':
    # Create models directory if it doesn't exist
    os.makedirs('models', exist_ok=True)
    # Download any missing prebuilt models (if available) before training/initialization
    try:
        download_models_if_missing()
    except Exception as e:
        logger.error(f"Error during model download step: {e}")

    # Initialize model and related artifacts before serving requests
    initialize()
    
    # Run the app
    # Run the Flask development server on the default port (5000)
    app.run(debug=True)
