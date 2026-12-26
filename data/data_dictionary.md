# Data Dictionary

## Cleaned crime data

`chicago_crimes_2025_cleaned.csv`

| Column | Type | Description |
|---|---|---|
| id | integer | Source incident identifier |
| case_number | string | Chicago Police case number |
| date | datetime | Incident date and time |
| year, month | integer | Calendar-year components |
| hour | integer | Hour of day, 0-23 |
| weekday | string | Day name |
| weekday_num | integer | Monday=0 through Sunday=6 |
| is_weekend | boolean | Saturday or Sunday |
| primary_type | string | Original Chicago crime type |
| description | string | Source incident description |
| crime_category | string | Analytical category: Violent, Property, Fraud & deception, Drugs & weapons, Public order, or Other |
| location_description | string | Source location description |
| arrest | boolean | Whether an arrest was recorded |
| domestic | boolean | Whether the incident was domestic |
| district | string | Zero-padded police district |
| ward | integer | City ward |
| community_area | integer | Chicago community-area code |
| community_area_name | string | Community-area name |
| population | number | ACS 2023 5-year population estimate |
| latitude, longitude | number | Block-level published coordinates |
| sample_weight | integer | Weight 3 for the systematic 1-in-3 sample |
| beat | string | Police beat |
| has_valid_coords | boolean | Coordinates fall within the Chicago bounding box |

## Community-area population

`community_area_population.csv`

Includes population, weighted incident count, incident rate per 10,000 residents,
and count/rate ranks.

## Derived outputs

`patrol_priority.csv` contains district-hour priority scores.
`community_area_clusters.csv` contains KMeans cluster assignments and profiles.
