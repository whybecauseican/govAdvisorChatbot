"""
User Profile Extraction Module
Extracts role, location, and level from user messages.
"""

import re
from typing import Dict, Optional, Tuple

# Common roles in Filipino/English
ROLES = {
    'president': 'President',
    'presidente': 'President',
    'pangulo': 'President',
    'vice president': 'Vice President',
    'bise presidente': 'Vice President',
    'bise pangulo': 'Vice President',
    'senator': 'Senator',
    'senadora': 'Senator',
    'congressman': 'Congressman',
    'congresswoman': 'Congresswoman',
    'representative': 'Representative',
    'mayor': 'Mayor',
    'alkalde': 'Mayor',
    'governor': 'Governor',
    'gobernador': 'Governor',
    'vice mayor': 'Vice Mayor',
    'bise alkalde': 'Vice Mayor',
    'vice governor': 'Vice Governor',
    'bise gobernador': 'Vice Governor',
    'barangay captain': 'Barangay Captain',
    'kapitan': 'Barangay Captain',
    'barangay chairman': 'Barangay Captain',
    'councilor': 'Councilor',
    'kagawad': 'Councilor',
    'board member': 'Board Member',
    'board': 'Board Member'
}

# Philippine regions and provinces
MAJOR_CITIES = [
    'Manila', 'Quezon City', 'Caloocan', 'Las Piñas', 'Makati', 'Malabon',
    'Mandaluyong', 'Marikina', 'Muntinlupa', 'Navotas', 'Parañaque', 'Pasay',
    'Pasig', 'San Juan', 'Taguig', 'Valenzuela', 'Pateros', 'Davao',
    'Cebu', 'Iloilo', 'Bacolod', 'Cagayan de Oro', 'Zamboanga', 'Iligan',
    'Angeles', 'Olongapo', 'Baguio', 'Batangas', 'Laguna', 'Cavite',
    'Bulacan', 'Pampanga', 'Rizal', 'Nueva Ecija'
]

PROVINCES = [
    'Abra', 'Agusan del Norte', 'Agusan del Sur', 'Aklan', 'Albay',
    'Antique', 'Apayao', 'Aurora', 'Basilan', 'Bataan', 'Batanes',
    'Batangas', 'Benguet', 'Biliran', 'Bohol', 'Bukidnon', 'Bulacan',
    'Cagayan', 'Camarines Norte', 'Camarines Sur', 'Camiguin',
    'Capiz', 'Catanduanes', 'Cavite', 'Cebu', 'Cotabato', 'Davao del Norte',
    'Davao del Sur', 'Davao Occidental', 'Davao Oriental', 'Dinagat Islands',
    'Eastern Samar', 'Guimaras', 'Ifugao', 'Ilocos Norte', 'Ilocos Sur',
    'Iloilo', 'Isabela', 'Kalinga', 'La Union', 'Laguna', 'Lanao del Norte',
    'Lanao del Sur', 'Leyte', 'Maguindanao', 'Marinduque', 'Masbate',
    'Metro Manila', 'NCR', 'Misamis Occidental', 'Misamis Oriental',
    'Mountain Province', 'Negros Occidental', 'Negros Oriental',
    'Northern Samar', 'Nueva Ecija', 'Nueva Vizcaya', 'Occidental Mindoro',
    'Oriental Mindoro', 'Palawan', 'Pampanga', 'Pangasinan', 'Quezon',
    'Quirino', 'Rizal', 'Romblon', 'Samar', 'Sarangani', 'Siquijor',
    'Sorsogon', 'South Cotabato', 'Southern Leyte', 'Sultan Kudarat',
    'Sulu', 'Surigao del Norte', 'Surigao del Sur', 'Tarlac', 'Tawi-Tawi',
    'Zambales', 'Zamboanga del Norte', 'Zamboanga del Sur',
    'Zamboanga Sibugay'
]


def extract_profile_from_message(message: str) -> Optional[Dict]:
    """
    Extract user profile (role, location, level) from message.
    
    Examples:
        "Mayor ng Quezon City" -> {"role": "Mayor", "scope": "Quezon City", "level": "Local"}
        "I'm a Senator" -> {"role": "Senator", "scope": "National", "level": "National"}
        "Congressman of Metro Manila" -> {"role": "Congressman", "scope": "Metro Manila", "level": "Regional"}
    
    Args:
        message: User's input message
    
    Returns:
        dict with keys: role, scope, level, or None if no profile detected
    """
    message_lower = message.lower()
    
    # Extract role
    detected_role = None
    for role_key, role_value in ROLES.items():
        if role_key in message_lower:
            detected_role = role_value
            break
    
    if not detected_role:
        return None
    
    # Extract location
    location = extract_location(message)
    if not location:
        # Default to National if no location specified for national roles
        if detected_role in ['President', 'Vice President', 'Senator', 'Representative']:
            location = 'National'
        else:
            location = None
    
    # Determine level based on role and location
    level = determine_level(detected_role, location)
    
    return {
        'role': detected_role,
        'scope': location or 'National',
        'level': level
    }


def extract_location(message: str) -> Optional[str]:
    """
    Extract location (city, province, region) from message.
    """
    message_clean = re.sub(r'[^\w\s]', ' ', message)
    words = message_clean.split()
    
    # Check for common location patterns
    location_patterns = [
        r'(?:ng|of|sa)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)',  # "ng Quezon City"
        r'([A-Z][a-z]+(?:\s+City)?)\s+(?:City|Province|Prov)',  # "Quezon City"
    ]
    
    # Try to find location in message
    for city in MAJOR_CITIES:
        if city.lower() in message.lower():
            return city
    
    for province in PROVINCES:
        if province.lower() in message.lower():
            return province
    
    # Pattern matching for "ng [Location]" or "of [Location]"
    pattern = r'(?:ng|of|sa)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)'
    matches = re.findall(pattern, message, re.IGNORECASE)
    if matches:
        potential_location = matches[0].strip()
        # Check if it matches known locations
        if potential_location in MAJOR_CITIES or potential_location in PROVINCES:
            return potential_location
        # Return anyway if it looks like a location (has capital letters)
        if potential_location and potential_location[0].isupper():
            return potential_location
    
    return None


def determine_level(role: str, location: Optional[str]) -> str:
    """
    Determine governance level based on role and location.
    
    Returns: "National", "Regional", "Provincial", "Local", "Municipal", "Barangay"
    """
    role_lower = role.lower()
    
    # National level
    if role_lower in ['president', 'vice president', 'senator', 'representative']:
        return 'National'
    
    # Regional/Provincial level
    if role_lower in ['governor', 'vice governor', 'board member']:
        return 'Provincial'
    
    # Local/Municipal level
    if role_lower in ['mayor', 'vice mayor']:
        if location and 'metro' in location.lower() or location == 'NCR':
            return 'Regional'
        return 'Local'
    
    # City/Municipal level
    if role_lower in ['councilor', 'kagawad']:
        return 'Municipal'
    
    # Barangay level
    if role_lower in ['barangay captain', 'kapitan']:
        return 'Barangay'
    
    # Default
    if location:
        if 'metro' in location.lower() or location == 'NCR':
            return 'Regional'
        if location in PROVINCES:
            return 'Provincial'
        if location in MAJOR_CITIES:
            return 'Local'
    
    return 'Local'


def format_location_for_search(location: str) -> str:
    """
    Format location for web search queries.
    Adds 'Philippines' if not present and formats properly.
    
    Args:
        location: Location string (e.g., "Quezon City")
    
    Returns:
        Formatted location string (e.g., "Quezon City Philippines")
    """
    if not location or location.lower() == 'national':
        return 'Philippines'
    
    # If location already contains Philippines, return as is
    if 'philippines' in location.lower():
        return location
    
    # Add Philippines
    return f"{location} Philippines"

