"""The flood incident record: news-reported street flooding, 2014-2026, with source URLs.

Each row is one reported flood *event* in one city on one date, with the places the report
names. Events are curated from news searches; every row carries its source URL and title so it
can be checked. Nothing here is inferred: if a report names no street, the row says so.

Resolution against the asset register (`data/flood_assets.json`) assigns a precision class:

  street   at least one named street matches a register street name in that city
  district a named district/landmark matches an OSM place name in that city
  city     the report names only the city

The record is not a complete inventory of flooding. It is what Arabic and English news search
returns for a bounded set of queries, and it is biased toward events with photographs and
toward recent years. That bias is reported, not corrected.
"""
from __future__ import annotations
import json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / "data" / "flood_assets.json"
OUT = ROOT / "data" / "flood_incidents.json"
PLACES = ROOT / "data" / "osm_places_egypt.json"

# (date, city, source_url, source_title, [named places as written in the report])
EVENTS = [
    ("2015-10-25", "alexandria", "https://www.masrawy.com/News/News_Regions/details/2015/10/25/681332",
     "بالصور- أنفاق وشوارع الإسكندرية تبتلع السيارات بسبب السيول", []),
    ("2015-10-25", "alexandria", "https://www.almasryalyoum.com/news/details/832654",
     "سيول مفاجئة تغرق الإسكندرية.. شلل مروري وشبكة الصرف خارج الخدمة", []),
    ("2015-11-04", "alexandria", "https://www.bbc.com/arabic/middleeast/2015/11/151104_alexandria_rain_egypt",
     "قتلى في موجة أمطار غزيرة تُغرق بعض قرى شمال مصر", []),
    ("2018-10-25", "alexandria", "https://www.elwatannews.com/news/details/3752565",
     "بالصور| غرق شوارع ومحال الإسكندرية بسبب الأمطار", []),
    ("2018-11-09", "alexandria", "https://www.masrawy.com/news/news_regions/details/2018/11/10/1460025",
     "في أول نوة.. لماذا غرقت شوارع الإسكندرية أمس؟", []),
    ("2019-10-22", "cairo", "https://www.elwatannews.com/news/details/4391099",
     "بينها صلاح سالم.. الأماكن المتأثرة بالأمطار الغزيرة في القاهرة",
     ["صلاح سالم", "طريق النصر", "ميدان الشهيد هشام بركات", "عباس العقاد", "ميدان الألف مسكن",
      "نفق العروبة", "شارع جوزيف تيتو", "طريق الأتوستراد", "نفق أحمد بدوى", "مصر الجديدة", "مدينة نصر"]),
    ("2019-10-23", "cairo", "https://www.france24.com/ar/20191024",
     "أمطار وسيول تغمر العاصمة المصرية وتشل حركة السير", []),
    ("2020-02-24", "cairo", "https://apnews.com/general-news-b91aa1804c34b7acf622922ece4ee2ed",
     "Heavy rains, flooding pummel Cairo and parts of Egypt", []),
    ("2020-03-13", "alexandria", "https://akhbarelyom.com/news/newdetails/3014415/1/",
     "منخفض التنين| سيول غير مسبوقة.. 15 صورة ترصد غرق شوارع الإسكندرية", []),
    ("2020-03-13", "alexandria", "https://www.masrawy.com/news/news_regions/details/2020/3/13/1741959",
     "ماذا فعلت السيول في سموحة بالإسكندرية؟", ["سموحة"]),
    ("2020-11-20", "alexandria", "https://www.masryalyoum.com/news/details/2092357",
     "الأمطار تحول ميدان فيكتور عمانويل و«باكوس» في الإسكندرية إلى بحيرة مياه",
     ["فيكتور عمانويل", "باكوس"]),
    ("2021-11-23", "alexandria", "https://www.almasryalyoum.com/news/details/2468860",
     "«المصري اليوم» ترصد غرق الإسكندرية في أمطار الـ«3 ساعات»",
     ["شارع النقل والهندسة", "سموحة"]),
    ("2021-11-22", "alexandria", "https://www.vetogate.com/4468220",
     "10 صور ترصد غرق شوارع وميادين وأنفاق الإسكندرية", []),
    ("2023-01-08", "cairo", "https://www.masrawy.com/news/news_egypt/details/2023/1/8/2352529",
     "الأمطار شديدة جدا.. رئيس صرف القاهرة يكشف الوضع الحالي للمحاور والشوارع", []),
    ("2026-12-02", "cairo", "https://almanassa.com/en/news/35289",
     "Fifth Settlement streets flood again despite government readiness claims", ["التجمع الخامس"]),
    ("2026-12-02", "cairo", "https://www.almasryalyoum.com/news/details/4426421",
     "سكان القاهرة الجديدة يشكون غرق الفيلات والجراجات وشلل المرور", ["القاهرة الجديدة"]),
    ("2026-12-06", "alexandria", "https://www.vetogate.com/5785275",
     "أمطار تضرب محرم بك والعجمي بالإسكندرية فجرًا", ["محرم بك", "العجمي"]),
    ("2026-12-06", "alexandria", "https://www.almasryalyoum.com/news/details/4429042",
     "نوة «قاسم» تغرق الإسكندرية", []),
    ("2026-12-16", "alexandria", "https://www.masrawy.com/news/news_regions/details/2026/12/16/3095170",
     "أمطار غزيرة تضرب الإسكندرية وتغرق شوارعها", []),

    ("2014-01-09", "alexandria", "https://www.almasryalyoum.com/news/details/373015",
     "بالصور.. سقوط أمطار غزيرة على الإسكندرية", []),
    ("2014-03-10", "cairo", "https://arabic.cnn.com/middleeast/2014/03/10/egypt-weather-storm",
     "سيول قاتلة تغرق مصر.. وحكومة محلب تعلن الطوارئ", []),
    ("2014-11-25", "alexandria", "https://www.elwatannews.com/news/details/604754",
     "أمطار غزيرة بالإسكندرية وتعطل المرور بطريق الكورنيش لانسداد المصبات", []),
    ("2016-12-01", "alexandria", "https://gate.ahram.org.eg/News/1335761.aspx",
     "بالصور.. غرق مناطق متفرقة من الإسكندرية بسبب الأمطار الغزيرة", []),
    ("2016-12-24", "alexandria", "https://www.elwatannews.com/news/details/1710960",
     "غرق بعض شوارع الإسكندرية بعد تساقط الأمطار بغزارة وانسداد الشنايش", []),
    ("2017-11-21", "cairo", "https://www.almasryalyoum.com/news/details/1221414",
     "الأمطار توقف السير بـصلاح سالم", []),
    ("2017-12-24", "alexandria", "https://almalnews.com/358195/",
     "غرق شوارع الإسكندرية رغم استعدادات المحافظة", []),
    ("2022-10-26", "cairo", "https://arabic.euronews.com/2022/10/26/egypt-heavy-rain-floods-the-streets-of-cairo",
     "أمطار غزيرة تغرق شوارع القاهرة", []),
    ("2022-12-25", "alexandria", "https://www.elfagr.org/4586585",
     "غرق شوارع غرب الإسكندرية بمياه الأمطار", ["غرب الإسكندرية"]),
    ("2022-12-25", "alexandria", "https://www.elbalad.news/5581973",
     "ليلة تحت المطر.. 15 صورة ترصد غرق مناطق وسط وغرب الإسكندرية", []),
    ("2024-01-28", "alexandria", "https://www.almasryalyoum.com/news/details/3087254",
     "أمطار الكرم تغرق شوارع غرب الإسكندرية", []),
    ("2024-02-14", "alexandria", "https://www.vetogate.com/5087886",
     "غرق شوارع العجمي وارتفاع نسبة الغياب في مدارس الإسكندرية", ["العجمي"]),
    ("2024-11-04", "cairo", "https://www.almasryalyoum.com/news/details/3298825",
     "أمطار غزيرة بشوارع القاهرة والمحافظات", []),
    ("2024-11-04", "cairo", "https://www.elbalad.news/6373107",
     "بسبب الأمطار.. شلل مروري على طريق الاتوستراد وكوبري 6 أكتوبر", ["الاتوستراد"]),
    ("2025-03-04", "alexandria", "https://www.vetogate.com/5361757",
     "غرق شوارع العجمي بالإسكندرية بمياه الأمطار", ["العجمي"]),
    ("2025-03-06", "cairo", "https://www.almasryalyoum.com/news/details/3394135",
     "عودة أمطار الشتاء.. المياه تغرق شوارع القاهرة والجيزة", []),
    ("2025-05-31", "alexandria", "https://www.masrawy.com/news/news_regions/details/2025/5/31/2796406",
     "الأمطار الغزيرة تغرق شوارع وأنفاق في الإسكندرية", []),
    ("2025-05-31", "alexandria", "https://www.almasryalyoum.com/news/details/3464158",
     "العاصفة الرعدية تحطم سيارات وتغرق الشوارع بالإسكندرية", []),

    ("2020-11-04", "alexandria", "https://www.soutalomma.com/Article/948471/",
     "محافظة الإسكندرية توضح حقيقة غرق شوارع سموحة في مياه الأمطار", ["سموحة"]),
    ("2023-10-15", "alexandria", "https://www.cairo24.com/1884283",
     "في أول شتواية.. تجمعات لمياه الأمطار بشوارع الإسكندرية", []),
    ("2026-11-14", "alexandria", "https://www.alwafd.news/6001179",
     "عاجل| غلق طريق القاهرة - الإسكندرية الصحراوي", []),
    ("2026-12-03", "alexandria", "https://www.almasryalyoum.com/news/details/4428123",
     "قاسم تضرب بقوة.. 12 صورة ترصد تجمعات مياه الأمطار بشوارع الإسكندرية", []),
    ("2026-12-03", "cairo", "https://www.almasryalyoum.com/news/details/4427386",
     "الأمطار تُغرق شوارع بالقاهرة والمحافظات", []),
    ("2026-12-03", "cairo", "https://www.almasryalyoum.com/news/details/4427580",
     "تصريف مياه الأمطار في التجمع الخامس", ["التجمع الخامس"]),

    ("2019-10-22", "cairo", "https://www.baladnaelyoum.com/610664",
     "الأمطار تغرق شوارع مدينة نصر", ["مدينة نصر"]),
    ("2026-03-25", "alexandria", "https://www.vetogate.com/5621511",
     "أمطار غزيرة تغرق شوارع غرب الإسكندرية والدفع بسيارات الكسح", []),

    ("2017-01-09", "alexandria", "https://www.almasryalyoum.com/news/details/1069459",
     "سيول وأمطار رعدية غزيرة تضرب الإسكندرية", []),
    ("2016-11-30", "cairo", "https://www.almasryalyoum.com/news/details/1049754",
     "موجة الأمطار: القاهرة تجتاز أول اختبار", []),
    ("2021-03-24", "alexandria", "https://www.almasryalyoum.com/news/details/2296117",
     "أمطار غزيرة تضرب الإسكندرية والساحل الشمالي وغرق الشوارع", []),
    ("2024-01-31", "cairo", "https://www.cairolive24.com/1947650",
     "أمطار غزيرة تتسبب في تراكمات للمياه بالشوارع في منطقة المهندسين", ["المهندسين"]),
    ("2026-12-28", "alexandria", "https://almalnews.com/2157024/",
     "أمطار تتواصل على الإسكندرية من مساء أمس بوتيرة متقطعة", []),
]


AMBIGUOUS = {"النصر", "الجمهوريه", "الحريه", "الجيش", "السوق", "المحطه", "المستشفي",
             "الامل", "السلام", "الوحده", "الرحمه", "الشهداء", "النور", "الزهور", "المعرض",
             "الكورنيش", "الترعه", "المدرسه", "المسجد", "الحديقه", "الميناء", "المطار",
             "ناصر", "المدينه", "الاسكندريه", "القاهره", "المحطه الرئيسيه"}

DISTRICTS = {"سموحه", "العجمي", "محرم بك", "سيدي بشر", "الرمل", "المنتزه", "العصافره", "المندره",
             "كرموز", "العطارين", "باكوس", "فيكتور عمانويل", "السيوف", "العواميد", "غرب الاسكندريه",
             "شرق الاسكندريه", "وسط الاسكندريه", "مصر الجديده", "مدينه نصر", "المعادي", "حلوان",
             "شبرا", "التجمع", "الزمالك", "المهندسين", "الدقي", "العجوزه", "الهرم", "فيصل",
             "الشرابيه", "الزيتون", "المطريه", "عين شمس", "حدائق القبه", "السيده زينب", "المقطم",
             "العبور", "الشروق", "العاشر من رمضان", "الجيزه", "الاسماعيليه", "القناطر", "بنها"}


def norm(t):
    t = str(t or "")
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ـ", "")):
        t = t.replace(a, b)
    t = re.sub(r"^(شارع|طريق|ميدان|نفق|محور)\s+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def main():
    reg = json.loads(REG.read_text())
    assets = reg["assets"]
    by_city = {}
    for a in assets:
        by_city.setdefault(a["city"], {}).setdefault(norm(a["name"]), []).append(a["asset_id"])

    place_names = {}
    if PLACES.exists():
        for e in json.loads(PLACES.read_text()).get("elements", []):
            t = e.get("tags", {})
            nm = t.get("name") or t.get("name:ar")
            if nm:
                place_names.setdefault(norm(nm), []).append(
                    (e.get("lon"), e.get("lat"), t.get("place")))

    # article bodies fetched for a subset of the sources, keyed by url
    bodies = {}
    for f in (list(Path("/tmp/news").glob("*.url")) + list(Path("/tmp/news2").glob("*.url"))
              + list(Path("/tmp/news3").glob("*.url")) + list(Path("/tmp/news4").glob("*.url"))):
        u = f.read_text().strip()
        t = f.with_suffix(".txt")
        if t.exists():
            bodies[u] = t.read_text(errors="ignore")

    out = []
    for i, (date, city, url, title, places) in enumerate(EVENTS, start=1):
        hits, cls = [], "city"
        for p in places:
            n = norm(p)
            if n in by_city.get(city, {}):
                hits.extend(by_city[city][n][:5])
                cls = "street"
            elif n in place_names:
                hits.extend([])  # district-level: no single asset
                cls = "district" if cls != "street" else cls
        # scan the fetched article body for register street names in this city
        body_hits = []
        if url in bodies:
            body = norm(bodies[url])
            has_district = any(d in body for d in DISTRICTS)
            for nm, ids in by_city.get(city, {}).items():
                if len(nm) < 4 or nm not in body:
                    continue
                if nm in AMBIGUOUS and not has_district:
                    continue          # a common name with no district anchor is not a hit
                body_hits.extend(ids[:3])
        if body_hits:
            cls = "street"
            hits.extend(body_hits)
        out.append({"incident_id": f"FLI-{i:03d}", "date": date, "city": city,
                    "source_url": url, "source_title": title,
                    "named_places": places, "precision": cls,
                    "body_fetched": url in bodies,
                    "matched_asset_ids": sorted(set(hits)),
                    "n_matched_assets": len(set(hits))})

    # ---- rain conditioning (NASA POWER daily PRECTOTCORR) ----
    import datetime as dt
    rain = {}
    for n in ("alex", "cairo"):
        f = Path(os.environ.get("ROADGUARD_FLOOD_DIR", ROOT.parent / "flood")) / "rain" / f"{n}.json"
        if f.exists():
            rain[n] = json.loads(f.read_text())["properties"]["parameter"]["PRECTOTCORR"]
    city_key = {"alexandria": "alex", "cairo": "cairo"}
    for x in out:
        p = rain.get(city_key[x["city"]], {})
        d = x["date"]
        v = p.get(d.replace("-", ""))
        prev = (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()
        vp = p.get(prev.replace("-", ""))
        x["rain_mm_event_day"] = v
        x["rain_mm_day_before"] = vp
        x["wet"] = bool((v is not None and v >= 1.0) or (vp is not None and vp >= 1.0))

    from collections import Counter
    summary = {
        "events": len(out),
        "by_city": dict(Counter(x["city"] for x in out)),
        "by_precision": dict(Counter(x["precision"] for x in out)),
        "by_year": dict(sorted(Counter(x["date"][:4] for x in out).items())),
        "events_with_named_place": sum(1 for x in out if x["named_places"]),
        "events_matching_a_street": sum(1 for x in out if x["precision"] == "street"),
        "distinct_matched_assets": len({a for x in out for a in x["matched_asset_ids"]}),
        "bodies_fetched": sum(1 for x in out if x["body_fetched"]),
        "wet_events": sum(1 for x in out if x["wet"]),
        "wet_street_events": sum(1 for x in out if x["wet"] and x["precision"] == "street"),
        "wet_matched_assets": len({a for x in out if x["wet"] for a in x["matched_asset_ids"]}),
    }
    OUT.write_text(json.dumps({"note": "news-reported flood events, curated with source URLs",
                               "summary": summary, "incidents": out}, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    for x in out:
        if x["precision"] != "city":
            print(f"  {x['incident_id']} {x['date']} {x['city']:<11} {x['precision']:<9} "
                  f"{x['n_matched_assets']} assets  {x['source_title'][:60]}")


if __name__ == "__main__":
    main()
