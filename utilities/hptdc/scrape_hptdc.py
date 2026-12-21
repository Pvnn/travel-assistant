#!/usr/bin/env python3
"""Scrape publicly allowed pages from https://hptdc.hp.gov.in/ into two-tier data.

Outputs (saved under `utilities/hptdc/data/` by default):
  Tier 1 — Structured DB-ready JSON & CSV:
    - hotels.json / hotels.csv
    - cafes_restaurants.json / cafes_restaurants.csv
    - attractions.json / attractions.csv
    - tourist_circuits.json / tourist_circuits.csv
    - offices_contacts.json / offices_contacts.csv
    - pdf_directory.txt (+ any public PDF packages found on homepage)

  Tier 2 — RAG Knowledge Base-ready JSONL:
    - knowledge_base.jsonl

  Metadata:
    - hptdc_summary.json

Robots.txt Compliance:
    Strictly skips all paths listed as Disallow in https://hptdc.hp.gov.in/robots.txt
    (including variants without trailing slashes):
      /login, /register, /forget-password, /profile, /dashboard, /account,
      /photo-gallery, /photo-gallery-detail, /attraction-detail,
      /tourist-circuits-detail, /cafe-restaurant-detail, /card-form,
      /booking-form, /admin, /backend, /storage, /vendor, /api, /tag, /page, /feed
    and URLs containing query parameters (?city=, ?type=, etc.).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://hptdc.hp.gov.in"
USER_AGENT = "TravelAssistantBot/1.0 (educational prototype; respects robots.txt)"

DISALLOWED_PREFIXES = (
    "/login",
    "/register",
    "/forget-password",
    "/profile",
    "/dashboard",
    "/account",
    "/photo-gallery",
    "/photo-gallery-detail",
    "/attraction-detail",
    "/tourist-circuits-detail",
    "/cafe-restaurant-detail",
    "/card-form",
    "/booking-form",
    "/admin",
    "/backend",
    "/storage",
    "/vendor",
    "/api",
    "/tag",
    "/page",
    "/feed",
)

CATEGORY_PAGES = {
    "heritage": "/heritage-hotels",
    "religious": "/relegious-hotels",
    "loghuts_cottages": "/loghuts",
    "tribal_tourism": "/tribal-tourism",
    "wedding_destination": "/wedding-destination",
}

GUIDE_AND_POLICY_PAGES = [
    ("travel_guide", "plan-your-visit", "/plan-your-visit"),
    ("travel_guide", "travel-tips", "/travel-tips"),
    ("travel_guide", "access", "/access"),
    ("food_culture", "cuisines", "/cuisines"),
    ("membership_cards", "cards", "/cards"),
    ("policy", "cancellation-refunds-policy", "/cancellation-refunds-policy"),
    ("policy", "all-cards-terms-and-conditions", "/all-cards-terms-and-conditions"),
    ("directory", "district-wise", "/district-wise"),
    ("directory", "city-wise", "/city-wise"),
]


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(text.replace("\xa0", " ").split()).strip()


def is_allowed_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.netloc and parsed.netloc != urlparse(BASE_URL).netloc:
        return False
    if parsed.query:
        return False
    path = parsed.path or "/"
    if "/feed" in path:
        return False
    for prefix in DISALLOWED_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return False
    return True


def extract_bg_image_url(el: Any) -> str | None:
    if not el:
        return None
    raw = el.get("data-background") or el.get("style") or ""
    m = re.search(r"url\((['\"]?)([^)'\"]+)\1\)", raw)
    if m:
        return urljoin(BASE_URL + "/", m.group(2).strip())
    return None


def extract_main_text(soup: BeautifulSoup) -> tuple[str, str]:
    """Return (page_heading, cleaned_main_body_text) without header/footer/script noise."""
    clone = BeautifulSoup(str(soup), "lxml")
    for tag in clone(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    h1 = clone.find("h1")
    title = clean_text(h1.get_text(" ", strip=True)) if h1 else ""
    main = clone.find("main") or clone.find("body") or clone
    lines: list[str] = []
    seen_last = ""
    for raw_line in main.get_text("\n").splitlines():
        line = clean_text(raw_line)
        if not line or line == seen_last:
            continue
        lines.append(line)
        seen_last = line
    return title, "\n".join(lines)


class HPTDCScraper:
    def __init__(self, delay_seconds: float = 0.25, timeout: int = 20, include_sitemap_details: bool = False):
        self.delay_seconds = delay_seconds
        self.timeout = timeout
        self.include_sitemap_details = include_sitemap_details
        self.sitemap_detail_prefixes = (
            "/cafe-restaurant-detail",
            "/attraction-detail",
            "/tourist-circuits-detail",
        )
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.errors: list[dict[str, Any]] = []
        self.requests_made = 0
        self.skipped_disallowed: list[str] = []

    def _is_permitted(self, full_url: str) -> bool:
        if is_allowed_url(full_url):
            return True
        if self.include_sitemap_details:
            parsed = urlparse(full_url)
            if parsed.netloc == urlparse(BASE_URL).netloc and not parsed.query:
                path = parsed.path or ""
                if any(path.startswith(p + "/") for p in self.sitemap_detail_prefixes):
                    return True
        return False

    def fetch(self, url: str) -> requests.Response | None:
        full_url = urljoin(BASE_URL + "/", url)
        if not self._is_permitted(full_url):
            self.skipped_disallowed.append(full_url)
            return None
        if self.requests_made > 0 and self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        self.requests_made += 1
        try:
            resp = self.session.get(full_url, timeout=self.timeout)
            if resp.status_code != 200:
                self.errors.append({"url": full_url, "status": resp.status_code})
                return None
            return resp
        except requests.RequestException as exc:
            self.errors.append({"url": full_url, "error": str(exc)})
            return None

    def scrape_hotel_categories(self) -> dict[int, list[str]]:
        mapping: dict[int, list[str]] = {}
        for category, path in CATEGORY_PAGES.items():
            resp = self.fetch(path)
            if not resp:
                continue
            soup = BeautifulSoup(resp.text, "lxml")
            for a in soup.select("a[href*='/hotel-detail/']"):
                m = re.search(r"/hotel-detail/(\d+)", a.get("href", ""))
                if not m:
                    continue
                hid = int(m.group(1))
                mapping.setdefault(hid, [])
                if category not in mapping[hid]:
                    mapping[hid].append(category)
        return mapping

    def _parse_district_city_cards(self, soup: BeautifulSoup, href_contains: str) -> list[dict[str, Any]]:
        """Walk sequential district/city/card blocks on HPTDC listing pages."""
        items: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        current_district: str | None = None
        current_city: str | None = None

        for el in soup.select("div.title.center.district, div.title.center.city, a.box_cat_rooms"):
            classes = el.get("class") or []
            if "district" in classes:
                h2 = el.find("h2")
                current_district = clean_text(h2.get_text(" ", strip=True)) if h2 else None
            elif "city" in classes:
                sm = el.find("small")
                current_city = clean_text(sm.get_text(" ", strip=True)) if sm else None
            elif el.name == "a":
                href = urljoin(BASE_URL + "/", el.get("href", ""))
                if href_contains not in href or href in seen_urls:
                    continue
                seen_urls.add(href)
                h3 = el.find("h3")
                name = clean_text(h3.get_text(" ", strip=True)) if h3 else clean_text(el.get_text(" ", strip=True))
                img = extract_bg_image_url(el.select_one(".background-image"))
                items.append(
                    {
                        "name": name,
                        "district": current_district,
                        "city": current_city,
                        "detail_url": href,
                        "banner_image": img,
                    }
                )
        return items

    def scrape_hotel_index(self) -> list[dict[str, Any]]:
        resp = self.fetch("/all-hotels")
        if not resp:
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        rows = self._parse_district_city_cards(soup, "/hotel-detail/")
        hotels: list[dict[str, Any]] = []
        for row in rows:
            m = re.search(r"/hotel-detail/(\d+)", row["detail_url"])
            if not m:
                continue
            hotels.append(
                {
                    "hotel_id": int(m.group(1)),
                    "listing_name": row["name"],
                    "district": row["district"],
                    "city": row["city"],
                    "url": row["detail_url"],
                    "banner_image": row["banner_image"],
                }
            )
        return hotels

    def scrape_hotel_detail(self, entry: dict[str, Any], categories: list[str]) -> dict[str, Any]:
        resp = self.fetch(entry["url"])
        hotel: dict[str, Any] = {
            "hotel_id": entry["hotel_id"],
            "name": entry["listing_name"],
            "district": entry["district"],
            "city": entry["city"],
            "categories": categories,
            "tagline": None,
            "description": None,
            "facilities": [],
            "address": None,
            "email": None,
            "phones": [],
            "distances": [],
            "nearby_hotels": [],
            "banner_image": entry["banner_image"],
            "images": [],
            "url": entry["url"],
        }
        if not resp:
            return hotel

        soup = BeautifulSoup(resp.text, "lxml")
        h1 = soup.find("h1")
        if h1:
            name_h1 = clean_text(h1.get_text(" ", strip=True))
            if name_h1:
                hotel["name"] = name_h1

        for h2 in soup.select("h2"):
            heading = clean_text(h2.get_text(" ", strip=True)).lower()
            title_div = h2.parent if h2.parent else None
            container = title_div.parent if title_div and title_div.parent else None

            if heading == "description" and container:
                sm = title_div.find("small") if title_div else None
                if sm:
                    hotel["tagline"] = clean_text(sm.get_text(" ", strip=True)) or None
                paras = [clean_text(p.get_text(" ", strip=True)) for p in container.select("p")]
                paras = [p for p in paras if p]
                if paras:
                    hotel["description"] = "\n\n".join(paras)

            elif heading == "facilities" and title_div:
                fac_items = [clean_text(li.get_text(" ", strip=True)) for li in title_div.select("li")]
                hotel["facilities"] = [f for f in fac_items if f]

            elif heading == "location" and container:
                for p in container.select("p"):
                    # Split on <br> by reading child nodes sequentially
                    current_label = None
                    buckets: dict[str, list[str]] = {}
                    for node in p.children:
                        if getattr(node, "name", None) in ("b", "strong"):
                            current_label = clean_text(node.get_text(" ", strip=True)).lower().rstrip(":")
                            buckets.setdefault(current_label, [])
                        elif getattr(node, "name", None) == "br":
                            current_label = None
                        elif current_label is not None:
                            txt = clean_text(node.get_text(" ", strip=True) if hasattr(node, "get_text") else str(node))
                            if txt:
                                buckets[current_label].append(txt)
                    if "address" in buckets:
                        hotel["address"] = " ".join(buckets["address"]) or None
                    if "email" in buckets:
                        email_str = " ".join(buckets["email"]).strip()
                        hotel["email"] = email_str or None
                    for phone_key in ("phone no.", "phone no", "phone", "tel", "contact"):
                        if phone_key in buckets and buckets[phone_key]:
                            raw_phone = " ".join(buckets[phone_key])
                            hotel["phones"] = [clean_text(x) for x in re.split(r"[,;/]", raw_phone) if clean_text(x)]
                            break

            elif heading == "distance" and container:
                dists = [clean_text(li.get_text(" ", strip=True)) for li in container.select("li")]
                if not dists:
                    dists = [clean_text(p.get_text(" ", strip=True)) for p in container.select("p")]
                hotel["distances"] = [d for d in dists if d]

        # Nearby hotels
        seen_nearby: set[int] = set()
        for a in soup.select("a[href*='/hotel-detail/']"):
            m = re.search(r"/hotel-detail/(\d+)", a.get("href", ""))
            if not m:
                continue
            nid = int(m.group(1))
            if nid == hotel["hotel_id"] or nid in seen_nearby:
                continue
            seen_nearby.add(nid)
            h3 = a.find("h3")
            nname = clean_text(h3.get_text(" ", strip=True)) if h3 else clean_text(a.get_text(" ", strip=True))
            if nname and nname.lower() != "read more":
                hotel["nearby_hotels"].append(
                    {"hotel_id": nid, "name": nname, "url": urljoin(BASE_URL + "/", a["href"])}
                )

        # Unique gallery images belonging to hotel uploads
        imgs: list[str] = []
        seen_imgs: set[str] = set()
        for img in soup.select("img[src*='/uploads/hotel_images/']"):
            src = urljoin(BASE_URL + "/", img.get("src", ""))
            if src not in seen_imgs:
                seen_imgs.add(src)
                imgs.append(src)
        hotel["images"] = imgs

        return hotel

    def _extract_nearby_hotels(self, soup: BeautifulSoup, exclude_hotel_id: int | None = None) -> list[dict[str, Any]]:
        nearby: list[dict[str, Any]] = []
        seen_nearby: set[int] = set()
        for a in soup.select("a[href*='/hotel-detail/']"):
            m = re.search(r"/hotel-detail/(\d+)", a.get("href", ""))
            if not m:
                continue
            nid = int(m.group(1))
            if (exclude_hotel_id is not None and nid == exclude_hotel_id) or nid in seen_nearby:
                continue
            seen_nearby.add(nid)
            h3 = a.find("h3")
            nname = clean_text(h3.get_text(" ", strip=True)) if h3 else clean_text(a.get_text(" ", strip=True))
            if nname and nname.lower() != "read more":
                nearby.append({"hotel_id": nid, "name": nname, "url": urljoin(BASE_URL + "/", a["href"])})
        return nearby

    def scrape_cafes_listing(self) -> list[dict[str, Any]]:
        """Scrape /cafe-restaurant-view (and detail pages only when --include-sitemap-details is set)."""
        resp = self.fetch("/cafe-restaurant-view")
        if not resp:
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        rows = self._parse_district_city_cards(soup, "/cafe-restaurant-detail/")
        cafes: list[dict[str, Any]] = []
        for row in rows:
            m = re.search(r"/cafe-restaurant-detail/(\d+)", row["detail_url"])
            cafe: dict[str, Any] = {
                "cafe_id": int(m.group(1)) if m else None,
                "name": row["name"],
                "district": row["district"],
                "city": row["city"],
                "facilities": [],
                "email": None,
                "phones": [],
                "nearby_hotels": [],
                "image": row["banner_image"],
                "images": [],
                "url": row["detail_url"] if self.include_sitemap_details else f"{BASE_URL}/cafe-restaurant-view",
                "source_url": f"{BASE_URL}/cafe-restaurant-view",
            }
            if self.include_sitemap_details:
                dresp = self.fetch(row["detail_url"])
                if dresp:
                    dsoup = BeautifulSoup(dresp.text, "lxml")
                    h1 = dsoup.find("h1")
                    if h1 and clean_text(h1.get_text(" ", strip=True)):
                        cafe["name"] = clean_text(h1.get_text(" ", strip=True))
                    for h2 in dsoup.select("h2"):
                        heading = clean_text(h2.get_text(" ", strip=True)).lower()
                        container = h2.parent.parent if h2.parent and h2.parent.parent else h2.parent
                        if heading == "facilities" and container:
                            facs = [clean_text(li.get_text(" ", strip=True)) for li in container.select("li")]
                            if not facs:
                                facs = [clean_text(p.get_text(" ", strip=True)) for p in container.select("p")]
                            cafe["facilities"] = [f for f in facs if f]
                        elif heading.startswith("reach ") and container:
                            email_el = container.select_one(".email p")
                            if email_el:
                                email_txt = clean_text(email_el.get_text(" ", strip=True))
                                if email_txt:
                                    cafe["email"] = email_txt
                            phone_el = container.select_one(".phone p")
                            if phone_el:
                                phone_txt = clean_text(phone_el.get_text(" ", strip=True))
                                if phone_txt:
                                    cafe["phones"] = [clean_text(p) for p in re.split(r"[,;/]", phone_txt) if clean_text(p)]
                            # Fallback regex over container text if .email/.phone classes absent
                            if not cafe["email"] or not cafe["phones"]:
                                block_txt = " | ".join(clean_text(x) for x in container.get_text("\n").splitlines() if clean_text(x))
                                if not cafe["email"]:
                                    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", block_txt)
                                    if emails:
                                        cafe["email"] = emails[0]
                                if not cafe["phones"]:
                                    phones = re.findall(r"(?:\+?\d[\d\s\-()]{6,}\d)", block_txt)
                                    cafe["phones"] = [clean_text(p) for p in phones if clean_text(p)]
                    cafe["nearby_hotels"] = self._extract_nearby_hotels(dsoup)
                    imgs: list[str] = []
                    seen_i: set[str] = set()
                    for img in dsoup.select("img[src*='/uploads/cafe_restaurant/']"):
                        src = urljoin(BASE_URL + "/", img.get("src", ""))
                        if src not in seen_i:
                            seen_i.add(src)
                            imgs.append(src)
                    cafe["images"] = imgs
            else:
                cafe["note"] = "Detail URL skipped to respect robots.txt Disallow: /cafe-restaurant-detail/"
            cafes.append(cafe)
        return cafes

    def scrape_attractions_listing(self) -> list[dict[str, Any]]:
        """Scrape /attraction listing page (and detail pages only when --include-sitemap-details is set)."""
        resp = self.fetch("/attraction")
        if not resp:
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        attractions: list[dict[str, Any]] = []
        seen: set[str] = set()

        for row in soup.select("div.row"):
            link = row.select_one("a[href*='/attraction-detail/']")
            if not link:
                continue
            href = urljoin(BASE_URL + "/", link.get("href", ""))
            if href in seen:
                continue
            seen.add(href)
            m = re.search(r"/attraction-detail/(\d+)", href)
            h5 = row.find("h5")
            title = ""
            if h5:
                h5_copy = BeautifulSoup(str(h5), "lxml").find("h5")
                for a in h5_copy.select("a"):
                    a.decompose()
                title = clean_text(h5_copy.get_text(" ", strip=True))
            paras = [clean_text(p.get_text(" ", strip=True)) for p in row.select("p")]
            description = "\n\n".join(p for p in paras if p) or None
            img_el = row.select_one("img[src]")
            img = urljoin(BASE_URL + "/", img_el["src"]) if img_el else None

            city = clean_text(title.split(",")[-1]) if "," in title else None
            attraction: dict[str, Any] = {
                "attraction_id": int(m.group(1)) if m else None,
                "name": title,
                "location": city,
                "description": description,
                "nearby_hotels": [],
                "image": img,
                "images": [],
                "url": href if self.include_sitemap_details else f"{BASE_URL}/attraction",
                "source_url": f"{BASE_URL}/attraction",
            }
            if self.include_sitemap_details:
                dresp = self.fetch(href)
                if dresp:
                    dsoup = BeautifulSoup(dresp.text, "lxml")
                    h1 = dsoup.find("h1")
                    if h1 and clean_text(h1.get_text(" ", strip=True)):
                        attraction["name"] = clean_text(h1.get_text(" ", strip=True))
                    for h2 in dsoup.select("h2"):
                        if clean_text(h2.get_text(" ", strip=True)).lower() == "description":
                            container = h2.parent.parent if h2.parent and h2.parent.parent else h2.parent
                            if container:
                                dparas = [clean_text(p.get_text(" ", strip=True)) for p in container.select("p")]
                                dparas = [p for p in dparas if p]
                                if dparas:
                                    attraction["description"] = "\n\n".join(dparas)
                    attraction["nearby_hotels"] = self._extract_nearby_hotels(dsoup)
                    imgs: list[str] = []
                    seen_i: set[str] = set()
                    for im in dsoup.select("img[src*='/uploads/tourist_attraction/']"):
                        src = urljoin(BASE_URL + "/", im.get("src", ""))
                        if src not in seen_i:
                            seen_i.add(src)
                            imgs.append(src)
                    attraction["images"] = imgs
            else:
                attraction["note"] = "Detail URL skipped to respect robots.txt Disallow: /attraction-detail/"
            attractions.append(attraction)
        return attractions

    def _parse_circuit_packages(self, body_text: str, circuit_id: int, circuit_name: str, url: str) -> list[dict[str, Any]]:
        """Extract Duration / Distance / Route tour packages from a circuit detail page."""
        packages: list[dict[str, Any]] = []
        lines = [clean_text(ln) for ln in body_text.splitlines() if clean_text(ln)]
        in_packages = False
        i = 0
        while i < len(lines):
            ln = lines[i]
            if "tour packages" in ln.lower():
                in_packages = True
                i += 1
                continue
            if not in_packages:
                i += 1
                continue
            # Look ahead for "Duration:" line right after a package title
            if i + 1 < len(lines) and lines[i + 1].lower().startswith("duration"):
                pkg_name = ln
                duration = None
                distance = None
                route = None
                i += 1
                while i < len(lines):
                    cur = lines[i]
                    low = cur.lower()
                    if low.startswith("duration"):
                        val = re.sub(r"^duration\s*:?\s*", "", cur, flags=re.IGNORECASE).strip()
                        if not val and i + 1 < len(lines) and not lines[i + 1].lower().startswith(("duration", "distance", "route")):
                            i += 1
                            val = lines[i]
                        duration = val or None
                    elif low.startswith("distance"):
                        val = re.sub(r"^distance\s*:?\s*", "", cur, flags=re.IGNORECASE).strip()
                        if not val and i + 1 < len(lines) and not lines[i + 1].lower().startswith(("duration", "distance", "route")):
                            i += 1
                            val = lines[i]
                        distance = val or None
                    elif low.startswith("route"):
                        val = re.sub(r"^route\s*:?\s*", "", cur, flags=re.IGNORECASE).strip()
                        if not val and i + 1 < len(lines) and not lines[i + 1].lower().startswith(("duration", "distance", "route")):
                            i += 1
                            val = lines[i]
                        route = val or None
                    else:
                        break
                    i += 1
                packages.append(
                    {
                        "circuit_id": circuit_id,
                        "circuit_name": circuit_name,
                        "package_name": pkg_name,
                        "duration": duration,
                        "distance": distance,
                        "route": route,
                        "source_url": url,
                    }
                )
                continue
            i += 1
        return packages

    def scrape_tourist_circuits(self) -> dict[str, Any]:
        """Scrape /tourist-circuits listing page (and detail pages only when --include-sitemap-details is set)."""
        resp = self.fetch("/tourist-circuits")
        if not resp:
            return {"overview": None, "circuits": [], "tour_packages": []}
        soup = BeautifulSoup(resp.text, "lxml")
        circuits: list[dict[str, Any]] = []
        tour_packages: list[dict[str, Any]] = []
        seen: set[int] = set()
        for a in soup.select("a[href*='/tourist-circuits-detail/']"):
            href = urljoin(BASE_URL + "/", a.get("href", ""))
            m = re.search(r"/tourist-circuits-detail/(\d+)", href)
            if not m:
                continue
            cid = int(m.group(1))
            if cid in seen:
                continue
            seen.add(cid)
            cname = clean_text(a.get_text(" ", strip=True))
            circuit: dict[str, Any] = {
                "circuit_id": cid,
                "name": cname,
                "description": None,
                "tour_packages_count": 0,
                "url": href if self.include_sitemap_details else f"{BASE_URL}/tourist-circuits",
                "source_url": f"{BASE_URL}/tourist-circuits",
            }
            if self.include_sitemap_details:
                dresp = self.fetch(href)
                if dresp:
                    dsoup = BeautifulSoup(dresp.text, "lxml")
                    _, dbody = extract_main_text(dsoup)
                    # Remove breadcrumb prefix if present
                    dbody_clean = re.sub(r"^.*?Home\s*>\s*Visit Himachal\s*>[^\n]*\n?", "", dbody, flags=re.S).strip()
                    circuit["description"] = dbody_clean or dbody
                    pkgs = self._parse_circuit_packages(dbody_clean or dbody, cid, cname, href)
                    circuit["tour_packages_count"] = len(pkgs)
                    tour_packages.extend(pkgs)
            else:
                circuit["note"] = "Detail URL skipped to respect robots.txt Disallow: /tourist-circuits-detail/"
            circuits.append(circuit)
        _, body = extract_main_text(soup)
        return {"overview": body, "circuits": circuits, "tour_packages": tour_packages}

    def scrape_contacts(self) -> tuple[list[dict[str, Any]], str]:
        resp = self.fetch("/contacts")
        if not resp:
            return [], ""
        soup = BeautifulSoup(resp.text, "lxml")
        _, raw_text = extract_main_text(soup)
        offices: list[dict[str, Any]] = []

        # Parse structured blocks separated by headings under "Marketing Offices" / "General Sales Agents"
        section = None
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        i = 0
        while i < len(lines):
            line = lines[i]
            low = line.lower()
            if "marketing offices" in low:
                section = "marketing_office"
                i += 1
                continue
            if "general sales agents" in low:
                section = "general_sales_agent"
                i += 1
                continue
            if section and low in {
                "shimla", "manali", "kullu", "dharamshala", "chandigarh", "new delhi",
                "delhi", "ahmedabad", "mumbai", "kolkata", "chennai", "thane",
                "pune", "jaipur", "bangalore", "bengaluru", "hyderabad", "surat",
                "vadodara", "amritsar", "ludhiana", "jalandhar", "dehradun",
                "lucknow", "guwahati", "nagpur", "indore", "bhopal", "cochin", "kochi",
            }:
                city = line
                i += 1
                block: list[str] = []
                while i < len(lines):
                    nxt = lines[i]
                    nxt_low = nxt.lower()
                    if (
                        "general sales agents" in nxt_low
                        or "useful links" in nxt_low
                        or "contacts" == nxt_low
                        or nxt_low in {
                            "shimla", "manali", "kullu", "dharamshala", "chandigarh", "new delhi",
                            "delhi", "ahmedabad", "mumbai", "kolkata", "chennai", "thane",
                            "pune", "jaipur", "bangalore", "bengaluru", "hyderabad", "surat",
                            "vadodara", "amritsar", "ludhiana", "jalandhar", "dehradun",
                            "lucknow", "guwahati", "nagpur", "indore", "bhopal", "cochin", "kochi",
                        }
                    ):
                        break
                    block.append(nxt)
                    i += 1
                joined = " | ".join(block)
                emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", joined)
                tel_m = re.search(r"Tel:\s*([^|]+)", joined, re.IGNORECASE)
                fax_m = re.search(r"Fax:\s*([^|]+)", joined, re.IGNORECASE)
                addr_lines = [b for b in block if not b.lower().startswith(("tel:", "fax:", "e-mail:", "email:", "website:")) and not re.fullmatch(r"[\w.+-]+@[\w.-]+\.\w+", b)]
                offices.append(
                    {
                        "type": section,
                        "city": city,
                        "address": clean_text(", ".join(addr_lines)) or None,
                        "phone": clean_text(tel_m.group(1)) if tel_m else None,
                        "fax": clean_text(fax_m.group(1)) if fax_m else None,
                        "emails": list(dict.fromkeys(emails)),
                        "source_url": f"{BASE_URL}/contacts",
                    }
                )
                continue
            i += 1

        return offices, raw_text

    def scrape_guide_pages(self) -> list[dict[str, Any]]:
        docs: list[dict[str, Any]] = []
        for doc_type, slug, path in GUIDE_AND_POLICY_PAGES:
            resp = self.fetch(path)
            if not resp:
                continue
            soup = BeautifulSoup(resp.text, "lxml")
            title, body = extract_main_text(soup)
            if not body:
                continue
            docs.append(
                {
                    "id": f"page:{slug}",
                    "doc_type": doc_type,
                    "title": title or slug.replace("-", " ").title(),
                    "district": None,
                    "city": None,
                    "url": f"{BASE_URL}{path}",
                    "text": body,
                    "metadata": {"slug": slug},
                }
            )
        return docs

    def fetch_pdf_text(self, pdf_url: str) -> str | None:
        if not shutil.which("pdftotext"):
            return None
        resp = self.fetch(pdf_url)
        if not resp or b"%PDF" not in resp.content[:10]:
            return None
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(resp.content)
            tmp_path = Path(tf.name)
        try:
            return subprocess.check_output(["pdftotext", "-layout", str(tmp_path), "-"], text=True, errors="replace")
        except subprocess.SubprocessError:
            return None
        finally:
            tmp_path.unlink(missing_ok=True)


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            out = {}
            for k in fieldnames:
                v = row.get(k)
                if isinstance(v, list):
                    if v and isinstance(v[0], dict):
                        out[k] = "; ".join(str(x.get("name") or x) for x in v)
                    else:
                        out[k] = "; ".join(str(x) for x in v)
                else:
                    out[k] = v
            writer.writerow(out)


def build_knowledge_base_docs(
    hotels: list[dict[str, Any]],
    cafes: list[dict[str, Any]],
    attractions: list[dict[str, Any]],
    circuits_data: dict[str, Any],
    guide_docs: list[dict[str, Any]],
    contacts_text: str,
    pdf_directory_text: str | None,
    packages_pdf_text: str | None,
) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []

    for h in hotels:
        parts = [f"Hotel: {h['name']}"]
        loc_bits = [x for x in (h.get("city"), h.get("district"), "Himachal Pradesh") if x]
        if loc_bits:
            parts.append(f"Location: {', '.join(loc_bits)}")
        if h.get("categories"):
            parts.append(f"Categories: {', '.join(h['categories'])}")
        if h.get("tagline"):
            parts.append(f"Tagline: {h['tagline']}")
        if h.get("description"):
            parts.append(f"Description: {h['description']}")
        if h.get("facilities"):
            parts.append(f"Facilities: {'; '.join(h['facilities'])}")
        if h.get("address"):
            parts.append(f"Address: {h['address']}")
        if h.get("email"):
            parts.append(f"Email: {h['email']}")
        if h.get("phones"):
            parts.append(f"Phones: {', '.join(h['phones'])}")
        if h.get("distances"):
            parts.append(f"Distances: {'; '.join(h['distances'])}")
        if h.get("nearby_hotels"):
            parts.append(f"Nearby Hotels: {', '.join(n['name'] for n in h['nearby_hotels'])}")

        docs.append(
            {
                "id": f"hotel:{h['hotel_id']}",
                "doc_type": "hotel",
                "title": h["name"],
                "district": h.get("district"),
                "city": h.get("city"),
                "url": h["url"],
                "text": "\n".join(parts),
                "metadata": {
                    "hotel_id": h["hotel_id"],
                    "categories": h.get("categories", []),
                    "facility_count": len(h.get("facilities", [])),
                },
            }
        )

    for c in cafes:
        parts = [f"Cafe/Restaurant: {c['name']}"]
        if c.get("city") or c.get("district"):
            parts.append(f"Location: {', '.join(x for x in (c.get('city'), c.get('district')) if x)}")
        if c.get("facilities"):
            parts.append(f"Facilities: {'; '.join(c['facilities'])}")
        if c.get("email"):
            parts.append(f"Email: {c['email']}")
        if c.get("phones"):
            parts.append(f"Phones: {', '.join(c['phones'])}")
        if c.get("nearby_hotels"):
            parts.append(f"Nearby Hotels: {', '.join(n['name'] for n in c['nearby_hotels'])}")
        docs.append(
            {
                "id": f"cafe:{c.get('cafe_id') or c['name']}",
                "doc_type": "cafe_restaurant",
                "title": c["name"],
                "district": c.get("district"),
                "city": c.get("city"),
                "url": c.get("url") or c["source_url"],
                "text": "\n".join(parts),
                "metadata": {"cafe_id": c.get("cafe_id")},
            }
        )

    for a in attractions:
        parts = [f"Attraction: {a['name']}"]
        if a.get("description"):
            parts.append(a["description"])
        if a.get("nearby_hotels"):
            parts.append(f"Nearby Hotels: {', '.join(n['name'] for n in a['nearby_hotels'])}")
        docs.append(
            {
                "id": f"attraction:{a.get('attraction_id') or a['name']}",
                "doc_type": "attraction",
                "title": a["name"],
                "district": None,
                "city": a.get("location"),
                "url": a.get("url") or a["source_url"],
                "text": "\n".join(parts),
                "metadata": {"attraction_id": a.get("attraction_id")},
            }
        )

    if circuits_data.get("overview"):
        docs.append(
            {
                "id": "page:tourist-circuits",
                "doc_type": "tourist_circuits",
                "title": "HPTDC Tourist Circuits",
                "district": None,
                "city": None,
                "url": f"{BASE_URL}/tourist-circuits",
                "text": circuits_data["overview"],
                "metadata": {"circuits": [c["name"] for c in circuits_data.get("circuits", [])]},
            }
        )

    for c in circuits_data.get("circuits", []):
        if c.get("description"):
            docs.append(
                {
                    "id": f"circuit:{c['circuit_id']}",
                    "doc_type": "tourist_circuit_detail",
                    "title": c["name"],
                    "district": None,
                    "city": None,
                    "url": c.get("url") or c["source_url"],
                    "text": c["description"],
                    "metadata": {"circuit_id": c["circuit_id"], "tour_packages_count": c.get("tour_packages_count", 0)},
                }
            )

    docs.extend(guide_docs)

    if contacts_text:
        docs.append(
            {
                "id": "page:contacts",
                "doc_type": "contacts",
                "title": "HPTDC Marketing Offices & General Sales Agents",
                "district": None,
                "city": None,
                "url": f"{BASE_URL}/contacts",
                "text": contacts_text,
                "metadata": {},
            }
        )

    if pdf_directory_text:
        docs.append(
            {
                "id": "pdf:hotels-and-cafe-directory",
                "doc_type": "pdf_directory",
                "title": "HPTDC Hotels and Cafes Official Directory (PDF)",
                "district": None,
                "city": None,
                "url": f"{BASE_URL}/public/Hotels%20and%20Cafe%20TDC.pdf",
                "text": pdf_directory_text,
                "metadata": {},
            }
        )

    if packages_pdf_text:
        docs.append(
            {
                "id": "pdf:homepage-packages",
                "doc_type": "pdf_packages",
                "title": "HPTDC Special Packages Announcement (PDF)",
                "district": None,
                "city": None,
                "url": packages_pdf_text.split("\n", 1)[0].replace("SOURCE: ", "").strip(),
                "text": packages_pdf_text,
                "metadata": {},
            }
        )

    return docs


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape public allowed pages from https://hptdc.hp.gov.in/")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("utilities/hptdc/data"),
        help="Directory where scraped Tier 1 & Tier 2 files will be saved.",
    )
    parser.add_argument("--delay", type=float, default=0.25, help="Delay between HTTP requests in seconds.")
    parser.add_argument(
        "--include-sitemap-details",
        action="store_true",
        help=(
            "Also fetch sitemap-listed public detail pages (/cafe-restaurant-detail/*, "
            "/attraction-detail/*, /tourist-circuits-detail/*) when authorized by the site owner. "
            "Private/auth/admin/API/form routes remain strictly skipped."
        ),
    )
    args = parser.parse_args()

    out_dir: Path = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    scraper = HPTDCScraper(delay_seconds=args.delay, include_sitemap_details=args.include_sitemap_details)

    print("[1/7] Scraping homepage for package PDF link...")
    home_resp = scraper.fetch("/")
    packages_pdf_url = None
    if home_resp:
        hsoup = BeautifulSoup(home_resp.text, "lxml")
        for a in hsoup.select("a[href*='/public/uploads/ads/']"):
            href = a.get("href", "")
            if href.lower().endswith(".pdf"):
                packages_pdf_url = urljoin(BASE_URL + "/", href)
                break

    print("[2/7] Scraping hotel categories...")
    category_map = scraper.scrape_hotel_categories()

    print("[3/7] Scraping /all-hotels index and all hotel detail pages...")
    hotel_entries = scraper.scrape_hotel_index()
    hotels: list[dict[str, Any]] = []
    for idx, entry in enumerate(hotel_entries, 1):
        print(f"  ({idx}/{len(hotel_entries)}) {entry['listing_name']} [id={entry['hotel_id']}]")
        hotels.append(scraper.scrape_hotel_detail(entry, category_map.get(entry["hotel_id"], [])))

    print("[4/7] Scraping cafes, attractions, and tourist circuits listings...")
    cafes = scraper.scrape_cafes_listing()
    attractions = scraper.scrape_attractions_listing()
    circuits_data = scraper.scrape_tourist_circuits()

    print("[5/7] Scraping contacts, guides, and policy pages...")
    offices, contacts_text = scraper.scrape_contacts()
    guide_docs = scraper.scrape_guide_pages()

    print("[6/7] Fetching public PDF directory...")
    pdf_directory_text = scraper.fetch_pdf_text("/public/Hotels%20and%20Cafe%20TDC.pdf")
    packages_pdf_text = None
    if packages_pdf_url:
        raw_pkg = scraper.fetch_pdf_text(packages_pdf_url)
        if raw_pkg and raw_pkg.strip():
            packages_pdf_text = f"SOURCE: {packages_pdf_url}\n\n{raw_pkg}"

    print("[7/7] Writing Tier 1 (JSON/CSV) and Tier 2 (JSONL) outputs...")
    # Tier 1 JSON
    (out_dir / "hotels.json").write_text(json.dumps(hotels, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "cafes_restaurants.json").write_text(json.dumps(cafes, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "attractions.json").write_text(json.dumps(attractions, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "tourist_circuits.json").write_text(json.dumps(circuits_data, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "tour_packages.json").write_text(json.dumps(circuits_data.get("tour_packages", []), indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "offices_contacts.json").write_text(json.dumps(offices, indent=2, ensure_ascii=False), encoding="utf-8")

    # Tier 1 CSV
    write_csv(
        out_dir / "hotels.csv",
        hotels,
        ["hotel_id", "name", "district", "city", "categories", "tagline", "description", "facilities", "address", "email", "phones", "distances", "nearby_hotels", "banner_image", "images", "url"],
    )
    write_csv(out_dir / "cafes_restaurants.csv", cafes, ["cafe_id", "name", "district", "city", "facilities", "email", "phones", "nearby_hotels", "image", "images", "url"])
    write_csv(out_dir / "attractions.csv", attractions, ["attraction_id", "name", "location", "description", "nearby_hotels", "image", "images", "url"])
    write_csv(out_dir / "tourist_circuits.csv", circuits_data["circuits"], ["circuit_id", "name", "tour_packages_count", "url"])
    write_csv(out_dir / "tour_packages.csv", circuits_data.get("tour_packages", []), ["circuit_id", "circuit_name", "package_name", "duration", "distance", "route", "source_url"])
    write_csv(out_dir / "offices_contacts.csv", offices, ["type", "city", "address", "phone", "fax", "emails", "source_url"])

    if pdf_directory_text:
        (out_dir / "pdf_directory.txt").write_text(pdf_directory_text, encoding="utf-8")
    if packages_pdf_text:
        (out_dir / "packages_announcement.txt").write_text(packages_pdf_text, encoding="utf-8")

    # Tier 2 RAG Knowledge Base JSONL
    kb_docs = build_knowledge_base_docs(
        hotels=hotels,
        cafes=cafes,
        attractions=attractions,
        circuits_data=circuits_data,
        guide_docs=guide_docs,
        contacts_text=contacts_text,
        pdf_directory_text=pdf_directory_text,
        packages_pdf_text=packages_pdf_text,
    )
    with (out_dir / "knowledge_base.jsonl").open("w", encoding="utf-8") as f:
        for doc in kb_docs:
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")

    # Summary & field coverage
    hotel_coverage = {}
    if hotels:
        for field in ("name", "district", "city", "categories", "description", "facilities", "address", "email", "phones", "distances", "nearby_hotels", "images"):
            hotel_coverage[field] = f"{sum(1 for h in hotels if h.get(field))}/{len(hotels)}"

    summary = {
        "source": BASE_URL,
        "scraped_at_utc": datetime.now(timezone.utc).isoformat(),
        "requests_made": scraper.requests_made,
        "errors": scraper.errors,
        "skipped_disallowed_count": len(scraper.skipped_disallowed),
        "counts": {
            "hotels": len(hotels),
            "cafes_restaurants": len(cafes),
            "attractions": len(attractions),
            "tourist_circuits": len(circuits_data.get("circuits", [])),
            "tour_packages": len(circuits_data.get("tour_packages", [])),
            "offices_contacts": len(offices),
            "guide_and_policy_pages": len(guide_docs),
            "pdf_directory_extracted": bool(pdf_directory_text),
            "packages_pdf_extracted": bool(packages_pdf_text),
            "knowledge_base_docs": len(kb_docs),
        },
        "hotel_field_coverage": hotel_coverage,
        "packages_pdf_url": packages_pdf_url,
    }
    (out_dir / "hptdc_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== DONE ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
