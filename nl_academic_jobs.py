#!/usr/bin/env python3
"""
Hollanda akademik ilan takibi (lecturer / assistant professor / universitair docent ...)

GitHub Actions uzerinde gunluk calisacak sekilde hazirlandi (yerelde de calisir).

Her calistirmada:
  1. AcademicTransfer'dan her anahtar kelime icin ilanlari ceker
  2. Daha once gordugun ilanlari eler (seen_jobs.json)
  3. Yeni ilanlari e-posta ile gonderir ve new_jobs_latest.md dosyasina yazar

Gizli bilgiler ortam degiskeninden okunur (GitHub'da: Settings > Secrets):
  APIFY_TOKEN   (zorunlu)
  SMTP_USER, SMTP_PASS, MAIL_TO   (e-posta icin; yoksa e-posta atlanir)
  SMTP_HOST, SMTP_PORT            (opsiyonel, varsayilan Gmail SSL)
Istege bagli ayarlar (GitHub'da: Settings > Variables):
  KEYWORDS      virgulle ayrilmis liste, ornek: "assistant professor,lecturer"
  FIELD_FILTER  virgulle ayrilmis liste, ornek: "economics,finance"
"""

import json
import os
import smtplib
import sys
from datetime import date
from email.message import EmailMessage
from pathlib import Path

import requests

# ----------------------------- AYARLAR -----------------------------------


def env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return [x.strip() for x in raw.split(",") if x.strip()]


# "assistant professor" Hollanda'da cogu zaman "universitair docent (UD)" olarak ilan edilir.
KEYWORDS = env_list(
    "KEYWORDS",
    [
        "assistant professor",
        "lecturer",
        "senior lecturer",
        "tenure track",
        "universitair docent",
        "universitair hoofddocent",
    ],
)

# Alana gore daraltmak icin (bos = hepsi). Baslik/aciklamada gecmesi yeterli.
FIELD_FILTER = env_list("FIELD_FILTER", [])

# Baslikta gecerse atlanir
EXCLUDE = ["phd position", "phd candidate", "postdoc", "post-doc", "student assistant", "internship"]

# Maliyet: actor ~1.20 USD / 1000 ilan. Gunde tek istek, en yeni FETCH_LIMIT ilan.
# 80 ilan ~ 0.10 USD/gun ~ 3 USD/ay. Ilk calismada mevcut acik ilanlari yakalamak icin
# FIRST_RUN_LIMIT kadar (tek seferlik ~0.5 USD) cekilir.
FETCH_LIMIT = int(os.environ.get("FETCH_LIMIT", "80"))
FIRST_RUN_LIMIT = int(os.environ.get("FIRST_RUN_LIMIT", "400"))
# Tek calistirma icin Apify'a bildirilen en yuksek ucret (USD). Bu verilmezse Apify en kotu
# senaryoyu varsayip "not-enough-usage-to-run-paid-actor" (402) hatasi verebiliyor.
MAX_CHARGE_USD = float(os.environ.get("MAX_CHARGE_USD", "1.0"))

APIFY_ACTOR = "studio-amba~academictransfer-scraper"
APIFY_TOKEN = os.environ.get("APIFY_TOKEN", "")

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
MAIL_TO = os.environ.get("MAIL_TO", "")

try:
    BASE_DIR = Path(__file__).resolve().parent
except NameError:  # Jupyter / Colab
    BASE_DIR = Path.cwd()

SEEN_FILE = BASE_DIR / "seen_jobs.json"
LATEST_FILE = BASE_DIR / "new_jobs_latest.md"

# -------------------------------------------------------------------------


def first(item: dict, *keys, default=""):
    """Scraper cikti alan adlari degisebilir; ilk dolu olani al."""
    for k in keys:
        v = item.get(k)
        if v:
            return v
    return default


def fetch_latest(limit: int) -> list[dict]:
    """En yeni `limit` ilani tum alanlardan ceker (searchQuery bos = hepsi)."""
    url = f"https://api.apify.com/v2/acts/{APIFY_ACTOR}/run-sync-get-dataset-items"
    # proxyConfiguration gonderilmiyor: actor'un kendi varsayilani kullanilir.
    payload = {
        "searchQuery": "",
        "maxResults": limit,
    }
    params = {"token": APIFY_TOKEN, "maxTotalChargeUsd": MAX_CHARGE_USD}
    r = requests.post(url, params=params, json=payload, timeout=330)
    if not r.ok:
        # Apify'in hata govdesi asil nedeni soyler (yetersiz kredi, gecersiz girdi vb.)
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
    return r.json()


def load_seen() -> set:
    if SEEN_FILE.exists():
        return set(json.loads(SEEN_FILE.read_text(encoding="utf-8")))
    return set()


def save_seen(seen: set) -> None:
    SEEN_FILE.write_text(json.dumps(sorted(seen), indent=1), encoding="utf-8")


def matches_filters(job: dict) -> bool:
    text = json.dumps(job, ensure_ascii=False).lower()
    title = str(first(job, "jobTitle", "title", "name")).lower()
    if not any(k.lower() in title for k in KEYWORDS):
        return False
    if any(x in title for x in EXCLUDE):
        return False
    if FIELD_FILTER and not any(f.lower() in text for f in FIELD_FILTER):
        return False
    return True


def format_job(job: dict) -> str:
    title = first(job, "jobTitle", "title", "name", default="(basliksiz)")
    employer = first(job, "organisation", "employer", "company", "organization", "institution")
    deadline = first(job, "endDate", "deadline", "closingDate", "applicationDeadline")
    location = first(job, "city", "location")
    link = first(job, "url", "applyUrl", "link")
    parts = [f"- **{title}**"]
    meta = " | ".join(
        str(x) for x in (employer, location, f"Son basvuru: {deadline}" if deadline else "") if x
    )
    if meta:
        parts.append(f"  {meta}")
    parts.append(f"  {link}")
    return "\n".join(parts)


def mail_configured() -> bool:
    return bool(SMTP_USER and SMTP_PASS and MAIL_TO)


def send_mail(subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = MAIL_TO
    msg.set_content(body)
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=60) as s:
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)


def main() -> int:
    if not APIFY_TOKEN:
        print("APIFY_TOKEN ayarlanmamis (GitHub: Settings > Secrets and variables > Actions).", file=sys.stderr)
        return 1

    first_run = not SEEN_FILE.exists()
    seen = load_seen()
    new_jobs: dict[str, dict] = {}

    limit = FIRST_RUN_LIMIT if first_run else FETCH_LIMIT
    try:
        jobs = fetch_latest(limit)
    except Exception as e:
        print(f"[uyari] Ilanlar alinamadi: {e}", file=sys.stderr)
        return 1
    print(f"{len(jobs)} ilan alindi (limit {limit}).")

    for job in jobs:
        key = str(first(job, "url", "applyUrl", "link", "jobId", "id"))
        if not key or key in seen or key in new_jobs:
            continue
        if matches_filters(job):
            new_jobs[key] = job

    today = date.today().isoformat()
    if not new_jobs:
        print(f"{today}: yeni ilan yok.")
        # Ilk calisma bos cikarsa bile dosyayi olustur; yoksa her gun buyuk (pahali) ilk-calisma
        # sorgusu tekrarlanir.
        save_seen(seen)
        return 0

    header = f"# Hollanda akademik ilanlar - {today} ({len(new_jobs)} yeni)\n"
    if first_run:
        header += "\n_Ilk calistirma: su an acik olan tum eslesen ilanlar listelendi._\n"
    body = header + "\n" + "\n".join(format_job(j) for j in new_jobs.values()) + "\n"

    LATEST_FILE.write_text(body, encoding="utf-8")
    print(body)

    # E-posta GITMEDEN ilanlari "goruldu" olarak isaretleme: gonderim basarisiz olursa
    # ilanlar ertesi gun tekrar denenir.
    if mail_configured():
        send_mail(f"NL akademik ilanlar: {len(new_jobs)} yeni ({today})", body)
        print("E-posta gonderildi.")
    else:
        print("E-posta ayarlari yok; sadece Actions ozetine/dosyaya yazildi.")

    seen.update(new_jobs.keys())
    save_seen(seen)
    return 0


if __name__ == "__main__":
    code = main()
    if "ipykernel" not in sys.modules and "google.colab" not in sys.modules:
        sys.exit(code)
