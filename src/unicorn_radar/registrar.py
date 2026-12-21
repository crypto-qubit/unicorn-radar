"""New-company feed from the Israeli Companies Registrar (data.gov.il, public open data).

The dataset ("מאגר חברות - רשם החברות") is refreshed daily and new
incorporations are appended at the end, so the newest companies are read by
paging backwards from the last record.

Only public, non-personal fields are kept: company number, names, incorporation
date, type, status and city. Street address and "c/o" are dropped.

The tech score is a transparent heuristic on the company name and city, not a
trained model. It exists to shrink ~350 new companies a week to a list worth
reading by hand.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

API = "https://data.gov.il/api/3/action/datastore_search"
RESOURCE_ID = "f004176c-b85f-4542-8901-7b3176f9a054"
PAGE = 1000

F_NUMBER, F_NAME, F_NAME_EN = "מספר חברה", "שם חברה", "שם באנגלית"
F_TYPE, F_STATUS, F_DATE, F_CITY = "סוג תאגיד", "סטטוס חברה", "תאריך התאגדות", "שם עיר"


def _get(params: dict, retries: int = 3) -> dict:
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "unicorn-radar/0.1"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)["result"]
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def _parse_date(s: str) -> date | None:
    try:
        return datetime.strptime(s, "%d/%m/%Y").date()
    except (TypeError, ValueError):
        return None


def fetch_recent(days: int = 30, today: date | None = None) -> list[dict]:
    """Raw records incorporated in the last `days` days."""
    today = today or date.today()
    cutoff = today - timedelta(days=days)
    total = _get({"resource_id": RESOURCE_ID, "limit": 0})["total"]
    out, offset = [], total
    while offset > 0:
        offset = max(0, offset - PAGE)
        recs = _get({"resource_id": RESOURCE_ID, "limit": PAGE, "offset": offset})["records"]
        dates = [_parse_date(r.get(F_DATE)) for r in recs]
        out.extend(r for r, d in zip(recs, dates) if d and d >= cutoff)
        # Records are appended roughly in date order: stop once a whole page is older.
        if all(d is None or d < cutoff for d in dates):
            break
    return out


# --- tech heuristic ---------------------------------------------------------

STRONG = [r"A\.?I", r"LABS?", r"ROBOTIC\w*", r"CYBER\w*", r"QUANTUM", r"BIO\w*",
          r"THERAPEUTIC\w*", r"GENOMIC\w*", r"SEMICONDUCTOR\w*", r"AUTONOM\w*", r"DRONES?",
          r"PHOTONIC\w*", r"SPACE", r"SOFTWARE", r"TECHNOLOG\w*", r"\w+\.(?:IO|AI|DEV)",
          r"DATA", r"CLOUD", r"FINTECH", r"MEDTECH", r"DIAGNOSTIC\w*", r"SENS\w+",
          r"AGENTS?", r"SUPERINTELLIGENCE", r"ALGORITHM\w*", r"COMPUT\w+", r"NEURO\w*",
          r"INSURTECH", r"AGRITECH", r"FOODTECH", r"CLIMATE", r"ML", r"LLM", r"API"]
MEDIUM = [r"TECH", r"SYSTEMS?", r"DIGITAL", r"NETWORKS?", r"INNOVATION\w*", r"ANALYTIC\w*",
          r"PLATFORMS?", r"DYNAMICS", r"VENTURES", r"ENERGY", r"MOBILITY", r"VISION",
          r"INTELLIGENCE", r"SECURITY", r"HEALTH", r"MEDICAL"]
NEGATIVE = [r"SERVICES?", r"CONSTRUCTION", r"BUILD\w*", r"REAL\s+ESTATE", r"PROPERT\w+",
            r"HOLDINGS?", r"INVESTMENTS?", r"MANAGEMENT", r"CONSULT\w*", r"MARKETING",
            r"TRAD(?:E|ING)", r"IMPORT\w*", r"EXPORT\w*", r"RESTAURANT\w*", r"FOOD", r"CATERING",
            r"CLINIC", r"INSURANCE", r"TRANSPORT\w*", r"CLEANING", r"RENOVATION\w*",
            r"INSTALLATION\w*", r"REFRIGERATION", r"PLUMBING", r"ELECTRIC(?:AL|ITY)?",
            r"FURNITURE", r"FASHION", r"BEAUTY", r"EVENTS?", r"TRAVEL", r"TOURS?",
            r"ACCOUNTING", r"LAW", r"ADVOCATES?", r"PAYROLL", r"GARAGE", r"MOTORS?",
            r"CARS?", r"KITCHENS?", r"DESIGN", r"PRODUCTIONS?", r"ENTERPRISES", r"GROUP",
            r"STORE", r"SHOP", r"COFFEE", r"BAKERY", r"PHARM(?:ACY)?", r"FITNESS", r"STUDIO",
            # fund vehicles: interesting, but not startups
            r"GP", r"GPGP", r"FUND", r"PARTNERS", r"CAPITAL", r"DEPOSITS"]
NEGATIVE_HE = ["שירותי", "בניה", "בנייה", "נדל", "אחזקות", "השקעות", "יזמות", "ייעוץ", "שיווק",
               "סחר", "יבוא", "מסעד", "הובלות", "שיפוצ", "אינסטלציה", "ניקיון", "ביטוח",
               "קבלנ", "עבודות", "מזון", "קייטרינג", "רהיט", "תיירות", "הנהלת חשבונות"]
TECH_HUBS = {"תל אביב - יפו", "הרצליה", "רמת גן", "חיפה", "יקנעם עילית", "ירושלים", "פתח תקווה",
             "הוד השרון", "רעננה", "כפר סבא", "רחובות", "נס ציונה", "באר שבע", "גבעתיים",
             "ראש העין", "נתניה", "מודיעין-מכבים-רעות", "יהוד-מונוסון", "אור יהודה", "קיסריה"}

_STOP = {"LTD", "LIMITED", "L.T.D", "ISRAEL", "IL", "THE", "AND", "OF", "&"}


def _any(patterns: list[str], text: str) -> list[str]:
    hits = []
    for p in patterns:
        m = re.search(rf"(?<![A-Z]){p}(?![A-Z])", text)
        if m:
            hits.append(m.group(0))
    return hits


def tech_score(name_en: str, name_he: str, city: str) -> tuple[int, list[str]]:
    """0-100 and the reasons, in Hebrew, shown next to the score."""
    en = (name_en or "").upper()
    score, why = 0, []
    if not en:
        why.append("אין שם באנגלית")
        score -= 15
    strong, medium = _any(STRONG, en), _any(MEDIUM, en)
    if strong:
        score += 45
        why.append("מילת טכנולוגיה: " + ", ".join(strong[:3]))
    elif medium:
        score += 25
        why.append("מילה טכנולוגית חלשה: " + ", ".join(medium[:3]))
    neg = _any(NEGATIVE, en) + [w for w in NEGATIVE_HE if w in (name_he or "")]
    if neg:
        score -= 30
        why.append("נשמע כמו עסק מסורתי: " + ", ".join(neg[:3]))
    tokens = [t for t in re.split(r"[\s\-]+", en) if t and t not in _STOP]
    if re.search(r"\b(19|20)\d{2}\b", en) or re.search(r"\b[A-Z]\.\s?[A-Z]\.", en):
        score -= 15
        why.append("ראשי תיבות או שנה בשם")
    elif tokens and 1 <= len(tokens) <= 3:
        score += 20
        why.append("שם מותג קצר")
    if city in TECH_HUBS:
        score += 10
        why.append(f"עיר טכנולוגית: {city}")
    return max(0, min(100, score + 20)), why


# --- what the name suggests the company builds --------------------------------
# Ordered: the first match wins. "physical" marks the thesis focus on companies
# that build for the physical world.

CATEGORIES = [
    (r"ROBOTIC\w*|AUTONOM\w*|DRONES?|UAV", "רובוטיקה ואוטונומיה", True),
    (r"SPACE|AERO\w*|AVIONI\w*", "חלל ותעופה", True),
    (r"QUANTUM|PHOTONIC\w*|SEMICONDUCTOR\w*|CHIPS?", "חומרה ומחשוב", True),
    (r"SENS\w+|VISION|IMAGING", "חישה וראייה ממוחשבת", True),
    (r"ENERGY|CLIMATE|BATTER\w*|SOLAR", "אנרגיה ואקלים", True),
    (r"BIO\w*|THERAPEUTIC\w*|GENOMIC\w*|DIAGNOSTIC\w*|MEDTECH|NEURO\w*|HEALTH|MEDICAL", "בריאות וביו", False),
    (r"CYBER\w*|SECURITY|TRUST\w*", "סייבר ואבטחה", False),
    (r"FINTECH|PAY\w*|INSURTECH", "פינטק", False),
    (r"A\.?I|AGENTS?|LLM|ML|SUPERINTELLIGENCE|INTELLIGENCE|ALGORITHM\w*|NEURAL", "AI", False),
    (r"DATA|CLOUD|SOFTWARE|\w+\.(?:IO|DEV)|API|PLATFORMS?|LABS?|TECHNOLOG\w*|TECH|SYSTEMS?", "תוכנה וטכנולוגיה", False),
]


def category(name_en: str) -> tuple[str, bool]:
    en = (name_en or "").upper()
    for pattern, label, physical in CATEGORIES:
        if re.search(rf"(?<![A-Z])(?:{pattern})(?![A-Z])", en):
            return label, physical
    return "", False


# --- public record ------------------------------------------------------------

@dataclass
class Company:
    number: int
    name_he: str
    name_en: str
    incorporated: str  # ISO date
    city: str
    type: str
    status: str
    tech_score: int
    why: list[str] = field(default_factory=list)
    category: str = ""
    physical: bool = False


def to_company(rec: dict) -> Company | None:
    d = _parse_date(rec.get(F_DATE))
    if not d or "פרטית" not in (rec.get(F_TYPE) or ""):
        return None
    name_he = (rec.get(F_NAME) or "").replace("~", '"').strip()
    name_en = (rec.get(F_NAME_EN) or "").strip()
    city = (rec.get(F_CITY) or "").replace("~", "\"").strip()
    score, why = tech_score(name_en, name_he, city)
    cat, physical = category(name_en)
    return Company(int(rec[F_NUMBER]), name_he, name_en, d.isoformat(), city,
                   rec.get(F_TYPE) or "", rec.get(F_STATUS) or "", score, why, cat, physical)


def build(days: int = 30) -> list[dict]:
    seen, out = set(), []
    for rec in fetch_recent(days):
        c = to_company(rec)
        if c and c.number not in seen:
            seen.add(c.number)
            out.append(asdict(c))
    return sorted(out, key=lambda c: (c["incorporated"], c["tech_score"]), reverse=True)
