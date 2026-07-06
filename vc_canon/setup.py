# vc_canon/setup.py
# This script scrapes and formats high-signal VC wisdom into .txt files for ingestion into corpus/

import os
import requests
from bs4 import BeautifulSoup

CANON_DIR = "corpus/vc_canon"
os.makedirs(CANON_DIR, exist_ok=True)

# Paul Graham articles to include
PG_ARTICLES = [
    ("how_to_start", "http://paulgraham.com/start.html"),
    ("dont_scale", "http://paulgraham.com/ds.html"),
    ("determination", "http://paulgraham.com/determination.html")
]

# a16z + Founders Fund manifestos
EXTERNAL_DOCS = [
    ("software_eating_world", "https://a16z.com/2011/08/20/why-software-is-eating-the-world/"),
    ("all_markets_fintech", "https://a16z.com/2020/11/17/all-markets-are-fintech/"),
    ("marketplace_100_2024", "https://a16z.com/marketplace-100/"),
    ("ff_future_manifesto", "https://foundersfund.com/the-future/"),
    ("thiel_education_libertarian", "https://www.cato-unbound.org/2009/04/13/peter-thiel/education-libertarian/")
]

# Helper to extract PG articles
def scrape_pg(slug, url):
    r = requests.get(url)
    soup = BeautifulSoup(r.text, "html.parser")
    title = soup.find("title").text
    paragraphs = [p.text for p in soup.find_all("p")]
    text = f"{title}\n\n" + "\n\n".join(paragraphs)
    path = os.path.join(CANON_DIR, f"paul_graham__{slug}__tags-founder-vc.txt")
    with open(path, "w") as f:
        f.write(text)
    print(f"✅ Saved {path}")

# Helper to save externally hosted essays
def save_external(name, url, tags):
    r = requests.get(url)
    soup = BeautifulSoup(r.text, "html.parser")
    paragraphs = [p.text for p in soup.find_all("p")]
    title = soup.find("title").text.strip()
    text = f"{title}\n{url}\n\n" + "\n\n".join(paragraphs)
    path = os.path.join(CANON_DIR, f"{name}__tags-{tags}.txt")
    with open(path, "w") as f:
        f.write(text)
    print(f"✅ Saved {path}")

# Run all
for slug, url in PG_ARTICLES:
    scrape_pg(slug, url)

for name, url in EXTERNAL_DOCS:
    save_external(name, url, "vc")
