"""Tiny gazetteer: detect the country/region a story is about."""
from __future__ import annotations

import re
from collections import Counter

# country -> (region, extra aliases / demonyms / capitals)
COUNTRIES: dict[str, tuple[str, list[str]]] = {
    # Europe
    "UK": ("Europe", ["britain", "british", "united kingdom", "england", "scotland", "wales", "london", "starmer", "westminster",
                     "labour mps", "tory", "tories", "nhs", "downing street", "reform uk", "king charles"]),
    "Ireland": ("Europe", ["irish", "dublin"]),
    "France": ("Europe", ["french", "paris", "macron"]),
    "Germany": ("Europe", ["german", "berlin", "bundestag", "merz"]),
    "Italy": ("Europe", ["italian", "rome", "meloni"]),
    "Spain": ("Europe", ["spanish", "madrid"]),
    "Portugal": ("Europe", ["portuguese", "lisbon"]),
    "Netherlands": ("Europe", ["dutch", "amsterdam"]),
    "Belgium": ("Europe", ["belgian", "brussels"]),
    "Switzerland": ("Europe", ["swiss", "geneva", "zurich"]),
    "Austria": ("Europe", ["austrian", "vienna"]),
    "Poland": ("Europe", ["polish", "warsaw"]),
    "Ukraine": ("Europe", ["ukrainian", "kyiv", "kiev", "zelensky", "zelenskyy", "kharkiv", "odesa"]),
    "Russia": ("Europe", ["russian", "moscow", "kremlin", "putin"]),
    "Belarus": ("Europe", ["belarusian", "minsk", "lukashenko"]),
    "Greece": ("Europe", ["greek", "athens"]),
    "Turkey": ("Middle East", ["turkish", "türkiye", "ankara", "istanbul", "erdogan"]),
    "Sweden": ("Europe", ["swedish", "stockholm"]),
    "Norway": ("Europe", ["norwegian", "oslo"]),
    "Denmark": ("Europe", ["danish", "copenhagen", "greenland"]),
    "Finland": ("Europe", ["finnish", "helsinki"]),
    "Hungary": ("Europe", ["hungarian", "budapest", "orban", "orbán"]),
    "Romania": ("Europe", ["romanian", "bucharest"]),
    "Serbia": ("Europe", ["serbian", "belgrade"]),
    "Czech Republic": ("Europe", ["czech", "prague"]),
    # Middle East
    "Israel": ("Middle East", ["israeli", "jerusalem", "tel aviv", "netanyahu", "idf"]),
    "Palestine": ("Middle East", ["palestinian", "gaza", "west bank", "hamas", "ramallah"]),
    "Lebanon": ("Middle East", ["lebanese", "beirut", "hezbollah"]),
    "Syria": ("Middle East", ["syrian", "damascus", "aleppo"]),
    "Iran": ("Middle East", ["iranian", "tehran"]),
    "Iraq": ("Middle East", ["iraqi", "baghdad"]),
    "Saudi Arabia": ("Middle East", ["saudi", "riyadh"]),
    "UAE": ("Middle East", ["emirati", "dubai", "abu dhabi", "united arab emirates"]),
    "Qatar": ("Middle East", ["qatari", "doha"]),
    "Yemen": ("Middle East", ["yemeni", "houthi", "houthis", "sanaa"]),
    "Jordan": ("Middle East", ["jordanian", "amman"]),
    "Egypt": ("Africa", ["egyptian", "cairo"]),
    # Africa
    "Sudan": ("Africa", ["sudanese", "khartoum", "darfur", "rsf"]),
    "South Sudan": ("Africa", ["juba"]),
    "Ethiopia": ("Africa", ["ethiopian", "addis ababa", "tigray"]),
    "Somalia": ("Africa", ["somali", "mogadishu", "al-shabab"]),
    "Kenya": ("Africa", ["kenyan", "nairobi"]),
    "Nigeria": ("Africa", ["nigerian", "lagos", "abuja"]),
    "South Africa": ("Africa", ["south african", "johannesburg", "cape town", "pretoria"]),
    "DR Congo": ("Africa", ["congo", "congolese", "kinshasa", "goma", "drc"]),
    "Chad": ("Africa", ["chadian", "n'djamena"]),
    "Mali": ("Africa", ["malian", "bamako"]),
    "Niger": ("Africa", ["niamey"]),
    "Libya": ("Africa", ["libyan", "tripoli"]),
    "Morocco": ("Africa", ["moroccan", "rabat"]),
    "Algeria": ("Africa", ["algerian", "algiers"]),
    "Ghana": ("Africa", ["ghanaian", "accra"]),
    "Uganda": ("Africa", ["ugandan", "kampala"]),
    "Zimbabwe": ("Africa", ["zimbabwean", "harare"]),
    # Asia-Pacific
    "China": ("Asia", ["chinese", "beijing", "xi jinping", "shanghai", "hong kong"]),
    "Taiwan": ("Asia", ["taiwanese", "taipei"]),
    "Japan": ("Asia", ["japanese", "tokyo"]),
    "South Korea": ("Asia", ["south korean", "seoul"]),
    "North Korea": ("Asia", ["north korean", "pyongyang", "kim jong un"]),
    "India": ("Asia", ["indian", "delhi", "mumbai", "modi"]),
    "Pakistan": ("Asia", ["pakistani", "islamabad", "karachi", "lahore"]),
    "Afghanistan": ("Asia", ["afghan", "kabul", "taliban"]),
    "Bangladesh": ("Asia", ["bangladeshi", "dhaka"]),
    "Nepal": ("Asia", ["nepali", "nepalese", "kathmandu"]),
    "Sri Lanka": ("Asia", ["sri lankan", "colombo"]),
    "Myanmar": ("Asia", ["burma", "burmese", "yangon"]),
    "Thailand": ("Asia", ["thai", "bangkok"]),
    "Cambodia": ("Asia", ["cambodian", "phnom penh"]),
    "Vietnam": ("Asia", ["vietnamese", "hanoi"]),
    "Philippines": ("Asia", ["filipino", "manila"]),
    "Indonesia": ("Asia", ["indonesian", "jakarta"]),
    "Malaysia": ("Asia", ["malaysian", "kuala lumpur"]),
    "Singapore": ("Asia", ["singaporean"]),
    "Australia": ("Oceania", ["australian", "sydney", "melbourne", "canberra"]),
    "New Zealand": ("Oceania", ["new zealander", "wellington", "auckland"]),
    # Americas
    "USA": ("Americas", ["united states", "u.s.", "american", "washington", "trump", "white house",
                         "congress", "senate", "pentagon", "new york", "california", "texas", "florida"]),
    "Canada": ("Americas", ["canadian", "ottawa", "toronto", "carney"]),
    "Mexico": ("Americas", ["mexican", "mexico city", "sheinbaum"]),
    "Brazil": ("Americas", ["brazilian", "brasilia", "são paulo", "sao paulo", "lula"]),
    "Argentina": ("Americas", ["argentine", "argentinian", "buenos aires", "milei"]),
    "Chile": ("Americas", ["chilean", "santiago"]),
    "Colombia": ("Americas", ["colombian", "bogotá", "bogota"]),
    "Venezuela": ("Americas", ["venezuelan", "caracas", "maduro"]),
    "Peru": ("Americas", ["peruvian", "lima"]),
    "Ecuador": ("Americas", ["ecuadorian", "quito"]),
    "Cuba": ("Americas", ["cuban", "havana"]),
    "Haiti": ("Americas", ["haitian", "port-au-prince"]),
    "Jamaica": ("Americas", ["jamaican", "kingston"]),
    "Dominican Republic": ("Americas", ["dominican", "santo domingo"]),
    "Puerto Rico": ("Americas", ["puerto rican", "san juan"]),
    "Bolivia": ("Americas", ["bolivian", "la paz"]),
    "Panama": ("Americas", ["panamanian"]),
    "Guatemala": ("Americas", ["guatemalan"]),
    "Nicaragua": ("Americas", ["nicaraguan", "managua"]),
}

_PATTERNS: list[tuple[str, re.Pattern]] = []
for _country, (_region, _aliases) in COUNTRIES.items():
    names = [_country.lower()] + _aliases
    _PATTERNS.append(
        (_country, re.compile(r"(?<![\w-])(" + "|".join(re.escape(n) for n in names) + r")(?![\w-])", re.I))
    )
_US_RE = re.compile(r"\bUS\b")  # "US" only in capitals, so the word "us" doesn't match


def detect_region(title: str, text: str) -> str:
    """Return e.g. 'Ukraine · Europe', 'Global' or 'Asia (multiple)'."""
    counts: Counter = Counter()
    for country, pat in _PATTERNS:
        hits_title = len(pat.findall(title))
        hits_body = len(pat.findall(text))
        if country == "USA":
            hits_title += len(_US_RE.findall(title))
            hits_body += len(_US_RE.findall(text))
        score = hits_title * 3 + hits_body
        if score:
            counts[country] = score
    if not counts:
        return "Global"
    top = counts.most_common(3)
    country, score = top[0]
    region = COUNTRIES[country][0]
    # Several strong countries in different regions -> international story
    others = [c for c, s in top[1:] if s >= score * 0.8 and COUNTRIES[c][0] != region]
    if others:
        return f"{country} & {others[0]} · International"
    return f"{country} · {region}"
