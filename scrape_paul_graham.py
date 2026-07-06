# scrape_paul_graham.py

import os
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.paulgraham.com/"
ARTICLES_URL = f"{BASE_URL}articles.html"
CORPUS_DIR = "corpus"

os.makedirs(CORPUS_DIR, exist_ok=True)

# Step 1: Get all article links
response = requests.get(ARTICLES_URL)
soup = BeautifulSoup(response.content, "html.parser")

links = soup.find_all("a")
article_links = [link.get("href") for link in links if link.get("href") and link.get("href").endswith(".html")]

# Step 2: Download and save each article
for href in article_links:
    article_url = BASE_URL + href
    article_res = requests.get(article_url)
    article_soup = BeautifulSoup(article_res.content, "html.parser")

    # Try to find the main content
    paragraphs = article_soup.find_all("p")
    text = "\n\n".join(p.get_text() for p in paragraphs)

    if not text.strip():
        continue

    filename = href.replace(".html", "").replace("/", "_") + "__tags-vc-insight.txt"
    filepath = os.path.join(CORPUS_DIR, filename)
    with open(filepath, "w") as f:
        f.write(text)

    print(f"✅ Saved: {filename}")
