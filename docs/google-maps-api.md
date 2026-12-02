# Google Maps / Places API Research

## Purpose

My City will use the Google Places API (New) to retrieve information about businesses and places in Charlotte. This data will support the Discovery Feed and eventually the itinerary features.

## API Currently Implemented

Google Places API (New) - Text Search

Endpoint:
https://places.googleapis.com/v1/places:searchText

Example search:
"coffee shops in Charlotte, NC"

## Data Currently Retrieved

The API currently returns:

- Place name
- Formatted address
- Latitude
- Longitude
- Place types/categories

## How My City Will Use This Data

Place name:
Used to display the business name.

Address:
Used to display the business location.

Latitude/Longitude:
Used for location-based features and eventually itinerary distance calculations.

Place types:
Used to categorize places such as coffee shops, restaurants, stores, and other businesses.

## My City Data

Google Places will provide general place information, but My City will store its own application-specific information, including:

- User favorites
- User check-ins
- Rewards points
- Promotions
- Business-specific My City information
- User preferences
- Saved itineraries

## Current Test Result

The Google Places API was successfully connected to the FastAPI backend.

A request to:

GET /places?query=coffee

successfully returned Charlotte coffee shop results.

## Future API Use

Additional Google Maps Platform services may be used later for:

- Route distance
- Travel time
- Itinerary optimization
- Google Maps navigation links