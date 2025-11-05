// Global variables
let map;
let directionsService;
let directionsRenderer;
let markers = [];
let searchHistory = [];
let currentPrediction = null;

// DOM Elements
const predictionForm = document.getElementById('prediction-form');
const resultsContainer = document.getElementById('results-container');
const loadingSpinner = document.getElementById('loading-spinner');
const trafficLevel = document.getElementById('traffic-level');
const gaugeFill = document.getElementById('gauge-fill');
const confidenceValue = document.getElementById('confidence-value');
const predictionExplanation = document.getElementById('prediction-explanation');
const recommendationsContainer = document.getElementById('recommendations');
const historyList = document.getElementById('history-list');
const shareModal = document.getElementById('share-modal');
const shareLinkInput = document.getElementById('share-link-input');
const copyLinkBtn = document.getElementById('copy-link-btn');
const startLocationSelect = document.getElementById('start-location');
const endLocationSelect = document.getElementById('end-location');

// Initialize the application
document.addEventListener('DOMContentLoaded', () => {
    // Load locations from API
    loadLocations();
    
    // Load search history from localStorage
    loadSearchHistory();
    
    // Event listeners
    predictionForm.addEventListener('submit', handlePredictionSubmit);
    document.getElementById('new-search-btn').addEventListener('click', resetForm);
    document.getElementById('export-btn').addEventListener('click', exportReport);
    document.getElementById('share-btn').addEventListener('click', openShareModal);
    document.querySelector('.close-btn').addEventListener('click', closeShareModal);
    copyLinkBtn.addEventListener('click', copyShareLink);
    
    // Share buttons
    document.querySelectorAll('.share-btn').forEach(btn => {
        btn.addEventListener('click', () => shareVia(btn.dataset.platform));
    });
});

// Initialize Google Maps
function initMap() {
    // Default center (Bangalore)
    const bangalore = { lat: 12.9716, lng: 77.5946 };
    
    // Get the map container
    const mapContainer = document.getElementById('map');
    if (!mapContainer) {
        console.error('Map container not found');
        alert('Error: Map container not found. Please refresh the page and try again.');
        return;
    }

    // Verify Google Maps API is loaded
    if (!window.google || !window.google.maps) {
        console.error('Google Maps API not loaded');
        alert('Error: Google Maps failed to load. Please check your internet connection and refresh the page.');
        return;
    }

    // Create map
    map = new google.maps.Map(mapContainer, {
        center: bangalore,
        zoom: 12,
        styles: [
            {
                "featureType": "all",
                "elementType": "labels.text.fill",
                "stylers": [{"color": "#7c93a3"}, {"lightness": "-10"}]
            },
            {
                "featureType": "administrative.country",
                "elementType": "geometry",
                "stylers": [{"visibility": "on"}]
            },
            {
                "featureType": "administrative.province",
                "elementType": "geometry.stroke",
                "stylers": [{"color": "#a5b4c3"}]
            },
            {
                "featureType": "landscape",
                "elementType": "geometry.fill",
                "stylers": [{"color": "#f1f6fc"}]
            },
            {
                "featureType": "landscape.man_made",
                "elementType": "geometry.fill",
                "stylers": [{"color": "#f1f6fc"}]
            },
            {
                "featureType": "road",
                "elementType": "geometry.fill",
                "stylers": [{"color": "#b7c3cd"}]
            },
            {
                "featureType": "road",
                "elementType": "geometry.stroke",
                "stylers": [{"color": "#a6b5c3"}]
            },
            {
                "featureType": "transit.line",
                "elementType": "geometry",
                "stylers": [{"visibility": "on"}, {"color": "#b7c3cd"}]
            },
            {
                "featureType": "water",
                "elementType": "geometry.fill",
                "stylers": [{"color": "#a3c7df"}]
            }
        ]
    });
    
    // Initialize directions service and renderer
    directionsService = new google.maps.DirectionsService();
    directionsRenderer = new google.maps.DirectionsRenderer({
        map: map,
        suppressMarkers: true,
        polylineOptions: {
            strokeColor: '#4361ee',
            strokeWeight: 5,
            strokeOpacity: 0.7
        }
    });
    
    // Add traffic layer
    const trafficLayer = new google.maps.TrafficLayer();
    trafficLayer.setMap(map);
}

// Load locations from API
async function loadLocations() {
    try {
        const response = await fetch('/api/locations');
        const data = await response.json();
        
        if (data.locations && data.locations.length > 0) {
            populateLocationDropdowns(data.locations);
        } else {
            // Fallback locations if API fails
            const fallbackLocations = [
                'Koramangala', 'Indiranagar', 'Whitefield', 'Electronic City',
                'MG Road', 'Jayanagar', 'HSR Layout', 'Marathahalli',
                'Bannerghatta Road', 'Hebbal', 'Yelahanka', 'JP Nagar'
            ];
            populateLocationDropdowns(fallbackLocations);
        }
    } catch (error) {
        console.error('Error loading locations:', error);
        
        // Fallback locations if API fails
        const fallbackLocations = [
            'Koramangala', 'Indiranagar', 'Whitefield', 'Electronic City',
            'MG Road', 'Jayanagar', 'HSR Layout', 'Marathahalli',
            'Bannerghatta Road', 'Hebbal', 'Yelahanka', 'JP Nagar'
        ];
        populateLocationDropdowns(fallbackLocations);
    }
}

// Populate location dropdowns
function populateLocationDropdowns(locations) {
    // Clear existing options except the first one
    startLocationSelect.innerHTML = '<option value="" disabled selected>Select start location</option>';
    endLocationSelect.innerHTML = '<option value="" disabled selected>Select destination</option>';
    
    // Add locations to dropdowns
    locations.forEach(location => {
        const startOption = document.createElement('option');
        startOption.value = location;
        startOption.textContent = location;
        startLocationSelect.appendChild(startOption);
        
        const endOption = document.createElement('option');
        endOption.value = location;
        endOption.textContent = location;
        endLocationSelect.appendChild(endOption);
    });
}

// Handle form submission
async function handlePredictionSubmit(event) {
    event.preventDefault();
    
    // Show loading spinner
    loadingSpinner.style.display = 'flex';
    
    // Get form data
    const formData = {
        date: document.getElementById('date').value,
        time: document.getElementById('time').value,
        start_location: document.getElementById('start-location').value,
        end_location: document.getElementById('end-location').value,
        weather: document.getElementById('weather').value,
        event: document.getElementById('event').checked
    };
    
    try {
        // Call prediction API
        const response = await fetch('/api/predict', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(formData)
        });
        
        const data = await response.json();
        
        if (data.error) {
            throw new Error(data.error);
        }
        
        // Store current prediction
        currentPrediction = {
            ...formData,
            result: data,
            timestamp: new Date().toISOString()
        };
        
        // Add to search history
        addToSearchHistory(currentPrediction);
        
        // Display results
        displayResults(data, formData);
        
        // Show route on map
        showRoute(formData.start_location, formData.end_location, data.traffic_level);
        
    } catch (error) {
        console.error('Prediction error:', error);
        alert('Error making prediction: ' + error.message);
    } finally {
        // Hide loading spinner
        loadingSpinner.style.display = 'none';
    }
}

// Display prediction results
function displayResults(data, formData) {
    // Show results container
    resultsContainer.classList.remove('hidden');

    // Initialize map if it hasn't been initialized yet
    if (!map) {
        initMap();
    }
    
    // Update traffic level gauge
    trafficLevel.textContent = data.traffic_level;
    
    // Set gauge fill based on traffic level
    let fillPercentage = 0;
    let gaugeColor = '';
    
    switch (data.traffic_level.toLowerCase()) {
        case 'light':
            fillPercentage = 25;
            gaugeColor = 'var(--success-color)';
            break;
        case 'moderate':
            fillPercentage = 50;
            gaugeColor = 'var(--warning-color)';
            break;
        case 'heavy':
            fillPercentage = 75;
            gaugeColor = 'var(--moderate-color)';
            break;
        case 'severe':
            fillPercentage = 95;
            gaugeColor = 'var(--danger-color)';
            break;
    }
    
    gaugeFill.style.height = `${fillPercentage}%`;
    gaugeFill.style.background = gaugeColor;
    
    // Update confidence
    confidenceValue.textContent = `${Math.round(data.confidence)}%`;
    
    // Update explanation
    predictionExplanation.textContent = data.explanation;
    
    // Update factor bars
    updateFactorBars(data.factors);
    
    // Generate recommendations
    generateRecommendations(data, formData);
    
    // Scroll to results
    resultsContainer.scrollIntoView({ behavior: 'smooth' });
}

// Update factor bars
function updateFactorBars(factors) {
    const factorValues = {
        'low': 30,
        'medium': 60,
        'high': 90
    };
    
    // Update time factor
    const timeFactor = document.querySelector('#time-factor .factor-fill');
    timeFactor.style.width = `${factorValues[factors.time_factor]}%`;
    
    // Update weather factor
    const weatherFactor = document.querySelector('#weather-factor .factor-fill');
    weatherFactor.style.width = `${factorValues[factors.weather_factor]}%`;
    
    // Update day factor
    const dayFactor = document.querySelector('#day-factor .factor-fill');
    dayFactor.style.width = `${factorValues[factors.day_factor]}%`;
    
    // Update event factor
    const eventFactor = document.querySelector('#event-factor .factor-fill');
    eventFactor.style.width = `${factorValues[factors.event_factor]}%`;
}

// Generate recommendations based on prediction
function generateRecommendations(data, formData) {
    recommendationsContainer.innerHTML = '';
    
    const trafficLevel = data.traffic_level.toLowerCase();
    const recommendations = [];
    
    // Add recommendations based on traffic level
    if (trafficLevel === 'heavy' || trafficLevel === 'severe') {
        recommendations.push({
            icon: 'fa-clock',
            text: 'Consider delaying your journey by 1-2 hours if possible.'
        });
        recommendations.push({
            icon: 'fa-route',
            text: 'Use alternative routes to avoid congested areas.'
        });
    }
    
    if (trafficLevel === 'moderate' || trafficLevel === 'heavy' || trafficLevel === 'severe') {
        recommendations.push({
            icon: 'fa-bus',
            text: 'Consider using public transportation instead of driving.'
        });
    }
    
    // Add time-based recommendation
    const hour = parseInt(formData.time.split(':')[0]);
    if ((8 <= hour && hour <= 10) || (17 <= hour && hour <= 19)) {
        recommendations.push({
            icon: 'fa-business-time',
            text: 'You\'re traveling during peak hours. Consider adjusting your schedule if possible.'
        });
    }
    
    // Add weather-based recommendation
    if (formData.weather !== 'Normal') {
        recommendations.push({
            icon: 'fa-cloud-rain',
            text: `${formData.weather} conditions may slow traffic. Allow extra travel time.`
        });
    }
    
    // Add event-based recommendation
    if (formData.event) {
        recommendations.push({
            icon: 'fa-calendar-star',
            text: 'Local events are affecting traffic. Consider alternative routes.'
        });
    }
    
    // Add general recommendation
    recommendations.push({
        icon: 'fa-info-circle',
        text: 'Check real-time traffic updates before starting your journey.'
    });
    
    // Display recommendations
    recommendations.forEach(rec => {
        const recElement = document.createElement('div');
        recElement.className = 'recommendation';
        recElement.innerHTML = `
            <i class="fas ${rec.icon}"></i>
            <p>${rec.text}</p>
        `;
        recommendationsContainer.appendChild(recElement);
    });
}

// Show route on map
function showRoute(origin, destination, trafficLevel) {
    // Clear existing markers
    clearMarkers();
    
    // Set route color based on traffic level
    let routeColor;
    switch (trafficLevel.toLowerCase()) {
        case 'light':
            routeColor = '#4CAF50';
            break;
        case 'moderate':
            routeColor = '#FFC107';
            break;
        case 'heavy':
            routeColor = '#FF9800';
            break;
        case 'severe':
            routeColor = '#F44336';
            break;
        default:
            routeColor = '#4361ee';
    }
    
    // Update renderer options
    directionsRenderer.setOptions({
        polylineOptions: {
            strokeColor: routeColor,
            strokeWeight: 5,
            strokeOpacity: 0.7
        }
    });
    
    // Request directions
    directionsService.route({
        origin: origin + ', Bangalore',
        destination: destination + ', Bangalore',
        travelMode: google.maps.TravelMode.DRIVING,
        provideRouteAlternatives: true
    }, (response, status) => {
        if (status === 'OK') {
            directionsRenderer.setDirections(response);
            
            // Add markers for origin and destination
            const originLocation = response.routes[0].legs[0].start_location;
            const destinationLocation = response.routes[0].legs[0].end_location;
            
            // Add origin marker
            addMarker(originLocation, 'Origin: ' + origin, 'https://maps.google.com/mapfiles/ms/icons/green-dot.png');
            
            // Add destination marker
            addMarker(destinationLocation, 'Destination: ' + destination, 'https://maps.google.com/mapfiles/ms/icons/red-dot.png');
            
            // Fit map to show the route
            const bounds = new google.maps.LatLngBounds();
            bounds.extend(originLocation);
            bounds.extend(destinationLocation);
            map.fitBounds(bounds);
        } else {
            console.error('Directions request failed due to ' + status);
            alert('Could not display route on map. Please try again.');
        }
    });
}

// Add marker to map
function addMarker(position, title, icon) {
    const marker = new google.maps.Marker({
        position: position,
        map: map,
        title: title,
        icon: icon
    });
    
    markers.push(marker);
}

// Clear all markers from map
function clearMarkers() {
    markers.forEach(marker => marker.setMap(null));
    markers = [];
}

// Add to search history
function addToSearchHistory(prediction) {
    // Add to beginning of array
    searchHistory.unshift({
        id: Date.now(),
        start: prediction.start_location,
        end: prediction.end_location,
        date: prediction.date,
        time: prediction.time,
        traffic: prediction.result.traffic_level,
        timestamp: prediction.timestamp
    });
    
    // Limit history to 10 items
    if (searchHistory.length > 10) {
        searchHistory.pop();
    }
    
    // Save to localStorage
    localStorage.setItem('trafficSearchHistory', JSON.stringify(searchHistory));
    
    // Update history display
    updateHistoryDisplay();
}

// Load search history from localStorage
function loadSearchHistory() {
    const savedHistory = localStorage.getItem('trafficSearchHistory');
    if (savedHistory) {
        searchHistory = JSON.parse(savedHistory);
        updateHistoryDisplay();
    }
}

// Update history display
function updateHistoryDisplay() {
    historyList.innerHTML = '';
    
    if (searchHistory.length === 0) {
        historyList.innerHTML = '<p class="empty-state">Your search history will appear here</p>';
        return;
    }
    
    searchHistory.forEach(item => {
        const historyItem = document.createElement('div');
        historyItem.className = 'history-item';
        historyItem.dataset.id = item.id;
        
        const date = new Date(item.date).toLocaleDateString();
        const time = item.time;
        
        historyItem.innerHTML = `
            <div class="history-item-header">
                <span class="traffic-light ${item.traffic.toLowerCase()}"></span>
                <strong>${item.start} to ${item.end}</strong>
            </div>
            <div class="history-item-details">
                ${date} at ${time} - ${item.traffic} Traffic
            </div>
        `;
        
        historyItem.addEventListener('click', () => loadHistoryItem(item.id));
        historyList.appendChild(historyItem);
    });
}

// Load history item
function loadHistoryItem(id) {
    const item = searchHistory.find(h => h.id === id);
    if (!item) return;
    
    // Populate form with history item data
    document.getElementById('date').value = item.date;
    document.getElementById('time').value = item.time;
    document.getElementById('start-location').value = item.start;
    document.getElementById('end-location').value = item.end;
    
    // Submit form to get prediction
    predictionForm.dispatchEvent(new Event('submit'));
}

// Reset form
function resetForm() {
    predictionForm.reset();
    resultsContainer.classList.add('hidden');
    clearMarkers();
}

// Export report as PDF
function exportReport() {
    if (!currentPrediction) {
        alert('No prediction data to export');
        return;
    }
    
    alert('Export functionality would generate a PDF report with the current prediction data.');
    // In a real implementation, this would use a library like jsPDF to generate a PDF
}

// Open share modal
function openShareModal() {
    if (!currentPrediction) {
        alert('No prediction data to share');
        return;
    }
    
    // Generate share link (in a real app, this would be a unique URL)
    const shareLink = window.location.origin + '?share=' + btoa(JSON.stringify({
        start: currentPrediction.start_location,
        end: currentPrediction.end_location,
        date: currentPrediction.date,
        time: currentPrediction.time,
        traffic: currentPrediction.result.traffic_level
    }));
    
    shareLinkInput.value = shareLink;
    shareModal.style.display = 'flex';
}

// Close share modal
function closeShareModal() {
    shareModal.style.display = 'none';
}

// Copy share link
function copyShareLink() {
    shareLinkInput.select();
    document.execCommand('copy');
    
    // Show feedback
    copyLinkBtn.textContent = 'Copied!';
    setTimeout(() => {
        copyLinkBtn.textContent = 'Copy';
    }, 2000);
}

// Share via platform
function shareVia(platform) {
    if (!currentPrediction) return;
    
    const shareText = `Traffic from ${currentPrediction.start_location} to ${currentPrediction.end_location} is predicted to be ${currentPrediction.result.traffic_level}`;
    const shareUrl = window.location.href;
    
    let shareLink;
    
    switch (platform) {
        case 'whatsapp':
            shareLink = `https://wa.me/?text=${encodeURIComponent(shareText + ' ' + shareUrl)}`;
            break;
        case 'twitter':
            shareLink = `https://twitter.com/intent/tweet?text=${encodeURIComponent(shareText)}&url=${encodeURIComponent(shareUrl)}`;
            break;
        case 'facebook':
            shareLink = `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(shareUrl)}`;
            break;
        case 'email':
            shareLink = `mailto:?subject=Bangalore Traffic Prediction&body=${encodeURIComponent(shareText + '\n\n' + shareUrl)}`;
            break;
    }
    
    if (shareLink) {
        window.open(shareLink, '_blank');
    }
    
    // Close modal after sharing
    closeShareModal();
}

// Check for shared prediction in URL
function checkForSharedPrediction() {
    const urlParams = new URLSearchParams(window.location.search);
    const shareData = urlParams.get('share');
    
    if (shareData) {
        try {
            const data = JSON.parse(atob(shareData));
            
            // Populate form with shared data
            document.getElementById('date').value = data.date;
            document.getElementById('time').value = data.time;
            document.getElementById('start-location').value = data.start;
            document.getElementById('end-location').value = data.end;
            
            // Submit form to get prediction
            setTimeout(() => {
                predictionForm.dispatchEvent(new Event('submit'));
            }, 1000);
        } catch (error) {
            console.error('Error parsing shared data:', error);
        }
    }
}

// Check for shared prediction on page load
window.addEventListener('load', checkForSharedPrediction);