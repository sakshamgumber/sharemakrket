import io
import zipfile
import requests
from datetime import date
from requests.adapters import HTTPAdapter, Retry
import boto3
from db import create_database,retrieve_data_s3
from datetime import datetime
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
    "Connection": "keep-alive"
}

def _normalize_dates(s: str | None):
    """Return (ddmmyyyy, ddmmyy) given s in 'DDMMYYYY' or 'DDMMYY' or None (today)."""
    if not s:
        today = date.today()
        return today.strftime("%d%m%Y"), today.strftime("%d%m%y")
    s = s.strip()
    if len(s) == 8:  # DDMMYYYY
        dd, mm, yyyy = s[:2], s[2:4], s[4:]
        yy = yyyy[2:]
        return dd + mm + yyyy, dd + mm + yy
    if len(s) == 6:  # DDMMYY
        dd, mm, yy = s[:2], s[2:4], s[4:]
        yyyy = "20" + yy
        return dd + mm + yyyy, dd + mm + yy
    raise ValueError("date must be DDMMYYYY or DDMMYY (or None for today)")


def make_session():
    """Create a requests session with retries and cookies from NSE homepage."""
    session = requests.Session()
    retries = Retry(total=5, backoff_factor=2, status_forcelist=[500, 502, 503, 504, 429])
    session.mount("https://", HTTPAdapter(max_retries=retries))
    session.headers.update(HEADERS)
    session.get("https://www.nseindia.com", timeout=10)
    return session


def save_to_s3(content: bytes, bucket_name: str, key: str):
    """Save file content directly to S3."""
    s3 = boto3.client("s3")
    s3.put_object(Bucket=bucket_name, Key=key, Body=content)
    return f"s3://{bucket_name}/{key}"


def extract_first_mcap(zip_bytes: bytes, bucket_name: str, prefix: str):
    """Extract the first file starting with 'MCAP' from the zip and upload to S3."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = [n for n in z.namelist() if n.upper().startswith("MCAP")]
        if not names:
            return None
        name = names[0]
        content = z.read(name)
        key = f"MCAP/{name}"
        return save_to_s3(content, bucket_name, key)


def download_file(url: str, session=None, timeout: int = 30) -> bytes:
    """Download a file with retries and return content."""
    if session is None:
        session = make_session()
    resp = session.get(url, timeout=timeout, stream=True)
    resp.raise_for_status()
    return resp.content


def download_nse_files(bucket_name: str, current_date: str | None = None, prefix: str = "NSEBhavcopy"):
    """Download NSE files and upload directly to S3."""
    ddmmyyyy, ddmmyy = _normalize_dates(current_date)

    session = make_session()
    results = {}

    # CSV URL
    csv_url = f"https://archives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"
    pr_url = f"https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR{ddmmyy}.zip"

    # Download CSV
    try:
        csv_content = download_file(csv_url, session=session, timeout=30)
        key = f"{prefix}/sec_bhavdata_full_{ddmmyyyy}.csv"
        results["bhavcopy_csv"] = save_to_s3(csv_content, bucket_name, key)
    except Exception as e:
        results["bhavcopy_csv_error"] = str(e)

    # Download PR ZIP
    try:
        zip_content = download_file(pr_url, session=session, timeout=60)
        mcap_s3_path = extract_first_mcap(zip_content, bucket_name, prefix)
        results["mcap_file"] = mcap_s3_path or "No MCAP file found in PR zip"
        results["pr_url_used"] = pr_url
    except Exception as e:
        results["mcap_file_error"] = str(e)
        results["pr_url_used"] = pr_url

    return results


if __name__ == "__main__":
    import pprint
    currentdate=datetime.today()
    currentformatedate=currentdate.strftime("%d%m%Y")
    bucket = "bhavcopy-staging"
    try:
        result = download_nse_files(bucket,currentformatedate)
        engine=create_database()
        saved_data=retrieve_data_s3("bhavcopy-staging","MCAP","NSEBhavcopy",engine)
        pprint.pprint(saved_data)
    except Exception as e:
       print(e)
