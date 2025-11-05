# Bangalore Traffic Prediction System

An AI-powered traffic prediction system for Bangalore built with Flask, Machine Learning, and Google Maps integration.

## Features

- **Traffic Prediction**: Predict traffic levels (Light/Moderate/Heavy/Severe) based on date, time, location, weather, and events
- **Interactive Map**: Visualize routes with color-coded traffic density using Google Maps
- **Data Visualization**: Animated gauge, factor analysis, and recommendations
- **History & Sharing**: Save previous searches and share predictions
- **Responsive Design**: Works on desktop and mobile devices

## Tech Stack

- **Backend**: Python, Flask, Scikit-learn, XGBoost
- **Frontend**: HTML5, CSS3, JavaScript (ES6+)
- **Data Visualization**: Custom CSS animations and Google Maps API
- **Machine Learning**: Ensemble model (RandomForest + XGBoost + GradientBoost)

## Installation

1. Clone the repository:
   ```
   git clone <repository-url>
   cd traffic-prediction
   ```

2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

3. Set up environment variables:
   - Rename `.env.example` to `.env`
   - Add your Google Maps API key to the `.env` file

4. Prepare the dataset:
   - Download the "Bangalore Traffic Dataset" from Kaggle
   - Save it as `bangalore_traffic.csv` in the project root directory

5. Update Google Maps API key:
   - Open `index.html`
   - Replace `YOUR_GOOGLE_MAPS_API_KEY` with your actual API key

## Usage

1. Start the Flask server:
   ```
   python app.py
   ```

2. Open your browser and navigate to:
   ```
   http://localhost:5000
   ```

3. Enter your journey details:
   - Select date and time
   - Choose start and destination locations
   - Set weather conditions and event status
   - Click "Predict Traffic"

4. View the prediction results:
   - Traffic level with confidence score
   - Route visualization on the map
   - Contributing factors analysis
   - Personalized recommendations

## Project Structure

```
traffic-prediction/
├── app.py                # Flask backend + ML pipeline + API
├── index.html            # Frontend UI
├── style.css             # Styling + animations
├── script.js             # Frontend logic + Google Maps
├── requirements.txt      # Dependencies
├── README.md             # Instructions
├── .env                  # API keys
└── models/traffic_model.pkl  # Trained model
```

## API Endpoints

- `GET /`: Main application interface
- `POST /api/predict`: Get traffic prediction
  - Input: `{date, time, start_location, end_location, weather, event}`
  - Output: `{traffic_level, confidence, explanation, factors}`
- `GET /api/locations`: Get list of available locations

## Model Training

The system uses an ensemble machine learning model trained on the Bangalore Traffic Dataset. Features include:

- Time-based: hour, day of week, month, weekend flag, peak hour flag
- Location-based: start location, end location, distance
- Contextual: weather severity, event flag

The model is automatically trained on first run if no pre-trained model exists.

## Customization

- **Add more locations**: Extend the dataset with additional Bangalore locations
- **Adjust prediction factors**: Modify the feature engineering in `app.py`
- **Change UI theme**: Update color variables in `style.css`

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Acknowledgments

- Kaggle for providing the Bangalore Traffic Dataset
- Google Maps Platform for the mapping API