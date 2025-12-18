import os
import re
import urllib.request
import zipfile
import tempfile
from bs4 import BeautifulSoup
import streamlit as st

FORBIDDEN = r'\\/:*?"<>|'

def sanitize(text: str, repl: str) -> str:
    return re.sub(f"[{re.escape(FORBIDDEN)}]", repl, text).strip()

def fetch(url: str) -> bytes:
    req = urllib.request.urlopen(url)
    status = req.getcode()
    if status != 200:
        raise ValueError(f"Invalid URL (HTTP {status})")
    return req.read()

def download_pressbooks(book_url: str, out_dir: str, status_cb=None, progress_cb=None):
    soup = BeautifulSoup(fetch(book_url), "html.parser")
    chapters = soup.find_all(class_="toc__title")

    if not chapters:
        raise ValueError("Invalid URL. Make sure this is a PressBooks textbook (TOC not found).")

    bookTag = soup.find(class_="ml0")
    if bookTag:
        bookName = bookTag.get_text(strip=True)
    elif soup.title:
        bookName = soup.title.get_text(strip=True)
    else:
        bookName = "DownloadedBook"

    # sanitize book title for safe filenames
    bookName = sanitize(bookName, "-")
    bookName = re.sub(r"-{2,}", "-", bookName).strip("-")

    chapterLinks = []
    chapterNames = []

    for chapter in chapters:
        a = chapter.find("a")
        if not a or not a.get("href"):
            continue
        chapterLinks.append(a["href"])
        chapterNames.append(sanitize(a.get_text(strip=True), "_"))

    if not chapterLinks:
        raise ValueError("No chapters found to download.")

    saveFolder = os.path.join(out_dir, bookName)
    os.makedirs(saveFolder, exist_ok=True)

    total = len(chapterLinks)

    for i, link in enumerate(chapterLinks, start=1):
        if status_cb:
            status_cb(f"Downloading page {i} of {total}...")
        if progress_cb:
            progress_cb(i / total)

        html = fetch(link)
        chapterSoup = BeautifulSoup(html, "html.parser")
        mainContent = chapterSoup.find("div", class_="site-content")

        filePath = os.path.join(saveFolder, f"{i}-{chapterNames[i-1]}.html")
        with open(filePath, "w", encoding="utf-8") as f:
            f.write(str(mainContent) if mainContent else "")

    # return BOTH folder and book title so the ZIP can use it
    return saveFolder, bookName

def zip_folder(folder_path: str, zip_path: str) -> None:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder_path):
            for fn in files:
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, folder_path)
                z.write(full, arcname=rel)

# ---------------- Streamlit UI ----------------
st.set_page_config(page_title="Download That Book", page_icon="📚", layout="centered")
st.title("📚 Download That Book")
st.caption("Paste a PressBooks URL (table of contents). The app downloads chapters and returns a ZIP.")

url = st.text_input("PressBooks URL", placeholder="https://...")

if st.button("Download"):
    if not url.strip():
        st.error("Please enter a URL.")
        st.stop()

    progress = st.progress(0)
    status = st.empty()

    try:
        with tempfile.TemporaryDirectory() as tmp:
            folder, bookName = download_pressbooks(
                url.strip(),
                tmp,
                status_cb=lambda t: status.info(t),
                progress_cb=lambda p: progress.progress(min(max(p, 0.0), 1.0))
            )

            zip_filename = f"{bookName}.zip"
            zip_path = os.path.join(tmp, zip_filename)
            zip_folder(folder, zip_path)

            status.success("Done! Download your ZIP below.")
            with open(zip_path, "rb") as f:
                st.download_button(
                    "Download ZIP",
                    data=f,
                    file_name=zip_filename,
                    mime="application/zip",
                )
    except Exception as e:
        st.error(str(e))
