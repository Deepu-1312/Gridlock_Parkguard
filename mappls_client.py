import requests
import json

class MapplsClient:
    """
    MapmyIndia (Mappls) REST API Client for BTP ParkGuard Platform.
    Provides standard python wrappers for Mappls Reverse Geocoding and Driving Routing.
    """
    def __init__(self, api_key):
        self.api_key = api_key
        # Base URLs for Mappls REST APIs
        self.geocode_base = "https://apis.mappls.com/advancedmaps/v1"
        self.route_base = "https://apis.mappls.com/advancedmaps/v1"

    def reverse_geocode(self, lat, lon):
        """
        Convert coordinates (latitude, longitude) into a human-readable BTP address.
        API URL: https://apis.mappls.com/advancedmaps/v1/{api_key}/rev_geocode
        """
        if not self.api_key:
            return {"error": "API Key is missing."}
        
        endpoint = f"{self.geocode_base}/{self.api_key}/rev_geocode"
        params = {
            "lat": lat,
            "lng": lon
        }
        
        try:
            response = requests.get(endpoint, params=params, timeout=8)
            if response.status_code == 200:
                data = response.json()
                # Unpack address safely
                results = data.get("results", [])
                if results:
                    return {
                        "status": "success",
                        "formatted_address": results[0].get("formatted_address", "Address not found"),
                        "raw": results[0]
                    }
                return {"status": "error", "message": "No address returned for these coordinates."}
            return {
                "status": "error",
                "message": f"Mappls API returned status {response.status_code}",
                "detail": response.text
            }
        except Exception as e:
            return {"status": "error", "message": f"Network exception: {str(e)}"}

    def get_route_details(self, start_lat, start_lon, end_lat, end_lon):
        """
        Retrieve driving routing distance and duration between BTP start and end coordinates.
        API URL: https://apis.mappls.com/advancedmaps/v1/{api_key}/route
        """
        if not self.api_key:
            return {"error": "API Key is missing."}
        
        endpoint = f"{self.route_base}/{self.api_key}/route"
        # Mappls route coordinates are separated by semicolons (start_lon,start_lat;end_lon,end_lat)
        coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
        
        # Mappls Routing API query parameters
        params = {
            "route": coords,
            "alternatives": "false",
            "geometry": "polyline",
            "overview": "full",
            "steps": "false"
        }
        
        try:
            response = requests.get(endpoint, params=params, timeout=8)
            if response.status_code == 200:
                data = response.json()
                routes = data.get("routes", [])
                if routes:
                    distance_km = routes[0].get("distance", 0) / 1000.0
                    duration_mins = routes[0].get("duration", 0) / 60.0
                    return {
                        "status": "success",
                        "distance_km": round(distance_km, 2),
                        "duration_mins": round(duration_mins, 1),
                        "geometry": routes[0].get("geometry", "")
                    }
                return {"status": "error", "message": "No routes returned by Mappls API."}
            return {
                "status": "error",
                "message": f"Mappls Routing API returned status {response.status_code}",
                "detail": response.text
            }
        except Exception as e:
            return {"status": "error", "message": f"Network exception: {str(e)}"}
