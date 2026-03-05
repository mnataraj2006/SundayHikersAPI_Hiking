import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime
from fastapi import FastAPI
import threading
import time

app = FastAPI()

# -----------------------------------
# AUTO GENERATE YEAR URLS
# -----------------------------------

START_YEAR = 2022
CURRENT_YEAR = datetime.now().year

YEAR_URLS = []

for year in range(START_YEAR, CURRENT_YEAR + 1):
    if year == 2022:
        YEAR_URLS.append(f"https://sundayhikerspune.wordpress.com/{year}-past-pages/")
    else:
        YEAR_URLS.append(f"https://sundayhikerspune.wordpress.com/{year}-past-hikes/")


DATE_REGEX = re.compile(
    r"(\d{1,2})(?:st|nd|rd|th)?[-\s]?([A-Za-z]+)[-\s]?(\d{2,4})",
    re.IGNORECASE
)

cached_data = {
    "data": [],
    "total_hikes": 0,
    "years_detected": [],
    "missing_hike_numbers": []
}

# -----------------------------------
# SCRAPER FOR SINGLE YEAR
# -----------------------------------

def scrape_year(url):
    hikes = []

    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"})
    except:
        return hikes

    if response.status_code != 200:
        return hikes

    soup = BeautifulSoup(response.text, "html.parser")

    paragraphs = soup.find_all("p", class_="wp-block-paragraph")

    for i, p in enumerate(paragraphs):

        full_text = p.get_text(" ", strip=True)
        full_text = full_text.replace("\xa0", " ").replace('"', '')

        number_match = re.search(r"\b(\d{1,3})\.", full_text)
        if not number_match:
            continue

        hike_number = int(number_match.group(1))

        date_match = DATE_REGEX.search(full_text)

        if not date_match and i + 1 < len(paragraphs):
            next_text = paragraphs[i + 1].get_text(" ", strip=True)
            next_text = next_text.replace("\xa0", " ")
            date_match = DATE_REGEX.search(next_text)

        if not date_match:
            continue

        day = int(date_match.group(1))
        month_str = date_match.group(2).capitalize().replace("Sept", "Sep")
        year_raw = re.sub(r"\D", "", date_match.group(3))

        if len(year_raw) == 2:
            year = 2000 + int(year_raw)
        elif len(year_raw) == 4:
            year = int(year_raw)
        else:
            continue

        try:
            date_obj = datetime.strptime(
                f"{day}-{month_str}-{year}",
                "%d-%b-%Y"
            )
        except:
            try:
                date_obj = datetime.strptime(
                    f"{day}-{month_str}-{year}",
                    "%d-%B-%Y"
                )
            except:
                continue

        title = full_text
        title = re.sub(r"^\s*\d{1,3}\.\s*", "", title)
        title = DATE_REGEX.sub("", title).strip()

        hikes.append({
            "hike_number": hike_number,
            "title": title,
            "date": date_obj.strftime("%Y-%m-%d"),
            "year": date_obj.year,
            "month": date_obj.strftime("%B")
        })

    return hikes


# -----------------------------------
# SCRAPE ALL YEARS
# -----------------------------------

def scrape_all():
    all_hikes = []

    for url in YEAR_URLS:
        all_hikes.extend(scrape_year(url))

    unique = {h["hike_number"]: h for h in all_hikes}
    all_hikes = list(unique.values())

    all_hikes.sort(key=lambda x: x["hike_number"], reverse=True)

    numbers = sorted(h["hike_number"] for h in all_hikes)

    if numbers:
        expected = range(min(numbers), max(numbers) + 1)
        missing = sorted(set(expected) - set(numbers))
    else:
        missing = []

    return {
        "data": all_hikes,
        "total_hikes": len(all_hikes),
        "years_detected": sorted(set(h["year"] for h in all_hikes)),
        "missing_hike_numbers": missing
    }


# -----------------------------------
# AUTO REFRESH EVERY 10 MINUTES
# -----------------------------------

def auto_refresh():
    global cached_data
    while True:
        print("Refreshing data...")
        cached_data = scrape_all()
        print("Refresh complete")
        time.sleep(600)


threading.Thread(target=auto_refresh, daemon=True).start()


# -----------------------------------
# API ENDPOINTS
# -----------------------------------

@app.get("/hikes")
def get_hikes():
    return cached_data


@app.get("/stats")
def get_stats():
    return {
        "total_hikes": cached_data["total_hikes"],
        "years_detected": cached_data["years_detected"],
        "missing_hike_numbers": cached_data["missing_hike_numbers"]
    }


@app.get("/refresh")
def manual_refresh():
    global cached_data
    cached_data = scrape_all()
    return {"message": "Manual refresh completed"}