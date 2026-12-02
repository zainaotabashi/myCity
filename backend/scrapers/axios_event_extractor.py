import re
import requests
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup

# Preview-only Axios event candidate extractor.
# It DOES NOT write to MySQL. All results need manual verification.

RSS_URL = "https://api.axios.com/feed/audience/charlotte"
TODAY = date.today()
HEADERS = {"User-Agent": "myCity event discovery project"}
TIMEOUT = 30

EVENT_TITLE_KEYWORDS = [
    "things to do", "weekender", "events", "festival", "concert",
    "live music", "game", "match", "tournament", "race", "comedy",
    "performance", "film festival", "screening", "open house",
    "art happenings", "art exhibition", "art show", "market",
    "trivia night", "pop-up", "meetup", "workshop", "celebration",
    "fair", "parade", "fireworks", "marathon", "coming to charlotte",
]

EXCLUDED_TITLE_KEYWORDS = [
    "salary", "salaries", "top-paid", "data center", "data centers",
    "moratorium", "retirement", "retiring", "resigning", "resignation",
    "scandal", "traffic stops", "funding", "pipeline",
]

EVENT_CONTEXT_KEYWORDS = [
    "concert", "perform", "performance", "festival", "show", "game",
    "match", "race", "marathon", "screening", "exhibition", "trivia",
    "open house", "workshop", "market", "parade", "film", "musical",
    "play", "symphony", "live music", "takes place", "will play",
    "will perform", "doors open", "runs through", "on stage",
    "at spectrum center", "at bojang", "at belk theater",
    "at the arts factory", "at triple c", "at independent picture house",
]

EXCLUDED_CONTEXT_KEYWORDS = [
    "ticket presale", "presale begins", "tickets go on sale",
    "general public go on sale", "data reported", "according to data",
    "traffic stops", "black drivers", "searches involved",
    "retirement is effective", "retiring", "resigning", "moratorium",
    "salary:", "compared with last year", "years ago",
]

BUSINESS_HOURS_CONTEXT = [
    "business hours", "opening hours", "open monday", "open tuesday",
    "open wednesday", "open thursday", "open friday", "open saturday",
    "open sunday", "closed monday", "closed tuesday", "closed wednesday",
    "closed thursday", "closed friday", "closed saturday", "closed sunday",
    "weekdays:", "daily from",
]

MONTHS = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)

MONTH_DATE_PATTERN = re.compile(
    rf"""
    (?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s*)?
    \b({MONTHS})\.?\s+(\d{{1,2}})
    (?:\s*[-–]\s*(?:({MONTHS})\.?\s+)?(\d{{1,2}}))?
    (?:,\s*(\d{{4}}))?\b
    """,
    re.IGNORECASE | re.VERBOSE,
)
NUMERIC_DATE_PATTERN = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b")
TIME_PATTERN = re.compile(
    r"\b\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)\b",
    re.IGNORECASE,
)


def clean_html(value):
    return BeautifulSoup(value or "", "html.parser").get_text(" ", strip=True)


def get_element_text(item, tag_name):
    for child in item:
        if child.tag.split("}")[-1].lower() == tag_name.lower():
            return child.text or ""
    return ""


def parse_published_date(value):
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).date()
    except (TypeError, ValueError, OverflowError):
        return None


def fetch_articles():
    response = requests.get(RSS_URL, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    articles = []

    for item in root.iter():
        if item.tag.split("}")[-1].lower() != "item":
            continue

        title = get_element_text(item, "title").strip()
        url = get_element_text(item, "link").strip()
        published = parse_published_date(get_element_text(item, "pubDate").strip())
        description = clean_html(get_element_text(item, "description"))
        full_content = clean_html(get_element_text(item, "encoded"))
        body = full_content if len(full_content) > len(description) else description

        if title and body:
            articles.append({
                "title": title,
                "url": url,
                "text": body,
                "published_date": published,
            })
    return articles


def article_is_relevant(article):
    title = article["title"].lower()
    if any(word in title for word in EXCLUDED_TITLE_KEYWORDS):
        return False
    combined = f"{title} {article['text']}".lower()
    return (
        any(word in title for word in EVENT_TITLE_KEYWORDS)
        or any(word in combined for word in EVENT_CONTEXT_KEYWORDS)
    )


def month_number(value):
    aliases = {
        "jan": 1, "january": 1, "feb": 2, "february": 2,
        "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5,
        "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8,
        "august": 8, "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10, "nov": 11, "november": 11,
        "dec": 12, "december": 12,
    }
    return aliases.get(value.lower().rstrip("."))


def extract_date_mentions(text):
    results = []
    for match in MONTH_DATE_PATTERN.finditer(text):
        month = month_number(match.group(1))
        day = int(match.group(2))
        end_month = month_number(match.group(3)) if match.group(3) else month
        end_day = int(match.group(4)) if match.group(4) else None
        year = int(match.group(5)) if match.group(5) else None

        if not month or not 1 <= day <= 31:
            continue
        if end_day is not None and not 1 <= end_day <= 31:
            continue

        results.append({
            "text": match.group(0).strip(),
            "month": month,
            "day": day,
            "year": year,
            "range_end_month": end_month,
            "range_end_day": end_day,
            "position": match.start(),
            "context": text[max(0, match.start() - 180):min(len(text), match.end() + 180)],
        })

    for match in NUMERIC_DATE_PATTERN.finditer(text):
        month, day, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if year < 100:
            year += 2000
        try:
            date(year, month, day)
        except ValueError:
            continue
        results.append({
            "text": match.group(0), "month": month, "day": day,
            "year": year, "range_end_month": month, "range_end_day": None,
            "position": match.start(),
            "context": text[max(0, match.start() - 180):min(len(text), match.end() + 180)],
        })

    results.sort(key=lambda item: item["position"])
    deduped, seen_positions = [], set()
    for item in results:
        if item["position"] not in seen_positions:
            deduped.append(item)
            seen_positions.add(item["position"])
    return deduped


def infer_event_date(mention, published_date):
    # Explicit years are preferred. For dates without a year, do not blindly
    # roll a past date into next year; skip it for manual review instead.
    year = mention["year"]
    if year is None:
        if published_date is None:
            year = TODAY.year
        else:
            year = published_date.year
            try:
                possible = date(year, mention["month"], mention["day"])
            except ValueError:
                return None
            if possible < published_date:
                return None
    try:
        return date(year, mention["month"], mention["day"])
    except ValueError:
        return None


def guess_event_name(text, date_position):
    before = text[max(0, date_position - 160):date_position]
    parts = re.split(r"[|•\n]", before)
    name = parts[-1].strip(" .,:;—–-")
    if len(name) > 100:
        clauses = re.split(r"(?<=[.!?])\s+", name)
        name = clauses[-1].strip(" .,:;—–-")
    name = re.sub(r"\s+", " ", name)
    name = re.sub(r"^(?:what to expect:|if you go:|location:|start time:)\s*", "", name, flags=re.I)
    name = re.sub(r"\s+\$[\d,.+–-]+.*$", "", name)
    if not name or name.lower() in {"details", "tickets", "what to expect", "if you go"}:
        return None
    return name[:120]


def extract_candidates(articles):
    candidates, seen = [], set()

    for article in articles:
        if not article_is_relevant(article):
            continue

        text = article["text"]
        for mention in extract_date_mentions(text):
            context_lower = mention["context"].lower()

            if any(word in context_lower for word in EXCLUDED_CONTEXT_KEYWORDS):
                continue
            if any(word in context_lower for word in BUSINESS_HOURS_CONTEXT):
                continue
            # A date must have event-related language nearby; dates alone are
            # not enough. This is still heuristic and cannot guarantee accuracy.
            if not any(word in context_lower for word in EVENT_CONTEXT_KEYWORDS):
                continue

            estimated_date = infer_event_date(mention, article["published_date"])
            if estimated_date is None or estimated_date < TODAY:
                continue

            event_name = guess_event_name(text, mention["position"])
            key = ((event_name or "").lower(), estimated_date.isoformat(), article["url"])
            if key in seen:
                continue
            seen.add(key)

            candidates.append({
                "event_name_guess": event_name or "REVIEW REQUIRED — event name unclear",
                "article_title": article["title"],
                "article_url": article["url"],
                "published_date": article["published_date"],
                "date_text": mention["text"],
                "estimated_date": estimated_date,
                "range_end_month": mention["range_end_month"],
                "range_end_day": mention["range_end_day"],
                "times": TIME_PATTERN.findall(mention["context"]),
                "context": mention["context"],
            })
    return candidates


def print_candidates(articles, candidates):
    print(f"Axios articles retrieved: {len(articles)}")
    print(f"Potential individual event candidates: {len(candidates)}")
    print(f"Today's date: {TODAY}\n")
    print("PREVIEW ONLY — no database records changed.")
    print("Every candidate needs manual verification.\n")

    if not candidates:
        print("No candidates found. This does not prove there are no events.")
        return

    for index, item in enumerate(candidates, start=1):
        print("=" * 75)
        print(f"CANDIDATE {index}")
        print(f"Possible event name: {item['event_name_guess']}")
        print(f"Article: {item['article_title']}")
        print(f"Source URL: {item['article_url']}")
        if item["published_date"]:
            print(f"Article published: {item['published_date']}")
        print(f"Date mentioned: {item['date_text']}")
        print(f"Estimated start date: {item['estimated_date']}")
        if item["range_end_day"] is not None:
            print(
                f"Possible range end: month {item['range_end_month']}, "
                f"day {item['range_end_day']} (verify year)"
            )
        print(f"Possible times in nearby text: {item['times'] or 'None found'}")
        print(f"Context: {item['context']}\n")

    print("=" * 75)
    print(f"Total candidates: {len(candidates)}")


def main():
    try:
        articles = fetch_articles()
        candidates = extract_candidates(articles)
        print_candidates(articles, candidates)
    except requests.RequestException as error:
        print(f"Could not retrieve the Axios RSS feed: {error}")
    except ET.ParseError as error:
        print(f"Could not parse the Axios RSS feed: {error}")


if __name__ == "__main__":
    main()
