# app.py
# AI-Powered SEO Analyzer & Optimizer - Streamlit Single-File (No DB)
# Save as app.py and run: streamlit run app.py

import streamlit as st
import requests
from urllib.parse import urlparse
import urllib.robotparser
from bs4 import BeautifulSoup
import re
import json
import pandas as pd
import io

# # Optional NLP/semantic imports (graceful fallback)
# try:
#     from sentence_transformers import SentenceTransformer, util
#     SENTENCE_MODEL_AVAILABLE = True
#     SENTENCE_MODEL = SentenceTransformer('all-MiniLM-L6-v2')
# except Exception:
#     SENTENCE_MODEL_AVAILABLE = False
#     SENTENCE_MODEL = None

# st.set_page_config(page_title="AI-Powered SEO Analyzer", layout="wide")

# ---------- Utility functions ----------
def validate_url(url: str) -> str:
    if not url:
        return None
    parsed = urlparse(url)
    if not parsed.scheme:
        url = "http://" + url
        parsed = urlparse(url)
    if not parsed.netloc:
        return None
    return url

def allowed_by_robots(url: str, user_agent="*") -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.set_url(robots_url)
        rp.read()
        return rp.can_fetch(user_agent, url)
    except Exception:
        return True

def fetch_page(url: str, timeout=15) -> (str, str):
    headers = {"User-Agent": "AI-SEO-Analyzer/1.0"}
    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.url, resp.text
    except Exception:
        return None, None

def get_text_from_soup(soup):
    for s in soup(["script", "style", "noscript"]):
        s.decompose()
    text = soup.get_text(separator='\n')
    text = re.sub(r'\n\s*\n+', '\n\n', text).strip()
    return text

def count_syllables(word: str) -> int:
    word = word.lower()
    vowels = "aeiouy"
    count = 0
    if word and word[0] in vowels:
        count += 1
    for i in range(1, len(word)):
        if word[i] in vowels and word[i-1] not in vowels:
            count += 1
    if word.endswith("e") and count > 1:
        count -= 1
    if count == 0:
        count = 1
    return count

def flesch_reading_ease(text: str) -> float:
    sentences = re.split(r'[.!?]+', text)
    sentences = [s.strip() for s in sentences if s.strip()]
    total_sentences = max(1, len(sentences))
    words = re.findall(r'\w+', text)
    total_words = max(1, len(words))
    syllables = sum([count_syllables(w) for w in words])
    flesch = 206.835 - 1.015 * (total_words / total_sentences) - 84.6 * (syllables / total_words)
    return round(flesch, 2)

def top_terms(text: str, n=10):
    words = re.findall(r'\w+', text.lower())
    stop = set(["the","and","is","in","to","a","of","for","that","on","with","as","are","this","it","by","an"])
    filt = [w for w in words if len(w)>2 and w not in stop and not w.isdigit()]
    freq = {}
    for w in filt:
        freq[w] = freq.get(w,0)+1
    items = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    return items[:n]

def keyword_density(text: str, keyword: str) -> float:
    words = re.findall(r'\w+', text.lower())
    total = max(1, len(words))
    kw_count = sum(1 for w in words if w == keyword.lower())
    return round(100.0 * kw_count / total, 4)

def extract_json_ld(soup):
    scripts = soup.find_all("script", type="application/ld+json")
    jsons = []
    for s in scripts:
        try:
            if s.string:
                data = json.loads(s.string)
                jsons.append(data)
        except Exception:
            continue
    return jsons

def detect_faq_from_jsonld(jsonlds):
    for obj in jsonlds:
        if isinstance(obj, dict):
            typ = obj.get('@type') or obj.get('type')
            if typ and ("FAQ" in str(typ) or "Question" in str(typ)):
                return True
        if isinstance(obj, list):
            for o in obj:
                if isinstance(o, dict):
                    typ = o.get('@type') or o.get('type')
                    if typ and ("FAQ" in str(typ) or "Question" in str(typ)):
                        return True
    return False

# ---------- Scoring & recommendations ----------
def score_technical(features):
    score = 0
    weights = {"https":25,"mobile_viewport":20,"canonical":10,"robots_ok":15,"status_code_200":10,"has_schema":20}
    for k,w in weights.items():
        if features.get(k):
            score += w
    return round(score,2)

def score_onpage(features):
    score = 0
    title_len = features.get("title_len",0)
    if 40 <= title_len <= 70:
        score += 20
    elif title_len > 0:
        score += 10
    meta_len = features.get("meta_len",0)
    if 50 <= meta_len <= 160:
        score += 20
    elif meta_len > 0:
        score += 10
    if features.get("h1_count",0) >= 1:
        score += 15
    img_alt_ratio = features.get("img_alt_ratio", 1.0)
    if img_alt_ratio >= 0.8:
        score += 15
    elif img_alt_ratio > 0:
        score += 5
    flesch = features.get("flesch",0)
    if flesch >= 50:
        score += 15
    elif flesch >= 30:
        score += 7
    if features.get("keyword_in_title"):
        score += 8
    if features.get("keyword_in_meta"):
        score += 5
    return round(min(score,100),2)

def score_semantic(features):
    score = 0
    if features.get("has_faq"):
        score += 40
    if features.get("has_json_ld"):
        score += 30
    if features.get("concise_paragraphs"):
        score += 30
    return round(min(score,100),2)

def composite_score(tech,onp,sem):
    return round(0.35*tech + 0.40*onp + 0.25*sem, 2)

def generate_recommendations(features):
    recs = []
    if not features.get("https"):
        recs.append(("High", "Enable HTTPS (SSL/TLS)."))
    if not features.get("mobile_viewport"):
        recs.append(("High", "Add meta viewport for mobile support."))
    if not features.get("canonical"):
        recs.append(("Medium","Add canonical link tag."))
    if not features.get("robots_ok"):
        recs.append(("Medium","Review robots.txt rules."))
    if features.get("title_len",0) == 0:
        recs.append(("High","Add a descriptive <title> (40-70 chars)."))
    elif features.get("title_len",0) < 40:
        recs.append(("Medium","Consider a longer title including target keywords."))
    if features.get("meta_len",0) == 0:
        recs.append(("High","Add a meta description (50-160 chars)."))
    if features.get("img_count",0) > 0 and features.get("img_alt_ratio",0) < 0.8:
        recs.append(("Medium","Add descriptive alt text to images."))
    if features.get("flesch",0) < 30:
        recs.append(("Medium","Improve readability: simpler sentences."))
    if not features.get("has_faq"):
        recs.append(("Medium","Add FAQ or Q&A blocks for AEO."))
    if not features.get("has_json_ld"):
        recs.append(("Medium","Add JSON-LD structured data where appropriate."))
    return recs

# ---------- Streamlit UI ----------
st.title("AI-Powered SEO Analyzer & Optimizer (Streamlit, No DB)")
st.markdown("Enter a page URL and click **Analyze**. This demo performs single-page analysis (no sitewide crawl).")

with st.sidebar:
    st.header("Options")
    use_semantic = st.checkbox("Enable semantic checks (sentence-transformers)", value=False)
    max_para_chars = st.slider("Max characters for concise answer detection", 100, 1500, 400, step=50)
    st.markdown("Install `sentence-transformers` to enable semantic checks.")

url = st.text_input("Page URL (e.g. https://example.com/article)")

col1, col2 = st.columns([3,1])
with col2:
    analyze = st.button("Analyze")

if analyze:
    url = validate_url(url)
    if not url:
        st.error("Enter a valid URL.")
        st.stop()

    robots_ok = allowed_by_robots(url)
    if not robots_ok:
        st.warning("robots.txt may disallow crawling this URL.")

    st.info("Fetching page...")
    final_url, html = fetch_page(url)
    if not html:
        st.error("Failed to fetch page. JS-rendered pages may not work with simple requests.")
        st.stop()
    st.success(f"Fetched: {final_url}")

    soup = BeautifulSoup(html, "lxml")
    parsed = urlparse(final_url)
    features = {}
    features["https"] = parsed.scheme == "https"
    features["robots_ok"] = robots_ok
    features["status_code_200"] = True

    title_tag = soup.title.string.strip() if soup.title and soup.title.string else ""
    features["title"] = title_tag
    features["title_len"] = len(title_tag)

    meta_desc = ""
    md = soup.find("meta", attrs={"name":"description"})
    if md and md.get("content"):
        meta_desc = md.get("content").strip()
    if not meta_desc:
        og = soup.find("meta", attrs={"property":"og:description"})
        if og and og.get("content"):
            meta_desc = og.get("content").strip()
    features["meta"] = meta_desc
    features["meta_len"] = len(meta_desc)

    canonical = soup.find("link", attrs={"rel":"canonical"})
    features["canonical"] = True if canonical and canonical.get("href") else False

    viewport = soup.find("meta", attrs={"name":"viewport"})
    features["mobile_viewport"] = True if viewport and viewport.get("content") else False

    headings = {}
    for i in range(1,7):
        hs = soup.find_all(f"h{i}")
        headings[f"h{i}"] = len(hs)
    features["h1_count"] = headings.get("h1",0)
    features["headings"] = headings

    imgs = soup.find_all("img")
    img_count = len(imgs)
    img_alt = sum(1 for im in imgs if im.get("alt") and im.get("alt").strip())
    features["img_count"] = img_count
    features["img_alt_ratio"] = round((img_alt / img_count) if img_count>0 else 1.0, 2)

    links = [a.get("href") for a in soup.find_all("a", href=True)]
    internal_links = [l for l in links if l and urlparse(l).netloc == parsed.netloc]
    external_links = [l for l in links if l and urlparse(l).netloc and urlparse(l).netloc != parsed.netloc]
    features["internal_links_count"] = len(internal_links)
    features["external_links_count"] = len(external_links)

    jsonlds = extract_json_ld(soup)
    features["has_json_ld"] = len(jsonlds) > 0
    features["has_faq"] = detect_faq_from_jsonld(jsonlds)

    text = get_text_from_soup(soup)
    features["word_count"] = len(re.findall(r'\w+', text))
    features["flesch"] = flesch_reading_ease(text)

    paras = [p.get_text().strip() for p in soup.find_all("p") if p.get_text().strip()]
    concise = any(len(p) <= max_para_chars and len(p.split())>=5 for p in paras)
    features["concise_paragraphs"] = concise

    top_terms_list = top_terms(text, n=15)
    features["top_terms"] = top_terms_list

    main_keyword = ""
    if features["title"]:
        kws = re.findall(r'\w+', features["title"].lower())
        main_keyword = kws[0] if kws else ""
    features["keyword_in_title"] = bool(main_keyword and main_keyword in features["title"].lower())
    features["keyword_in_meta"] = bool(main_keyword and features["meta"] and main_keyword in features["meta"].lower())
    features["keyword_density_title_kw"] = keyword_density(text, main_keyword) if main_keyword else 0.0

    semantic_report = None
    if use_semantic:
        if SENTENCE_MODEL_AVAILABLE and SENTENCE_MODEL:
            try:
                sample_sentences = paras[:10]
                if sample_sentences:
                    emb_page = SENTENCE_MODEL.encode(sample_sentences, convert_to_tensor=True)
                    emb_terms = SENTENCE_MODEL.encode([t for t,_ in top_terms_list], convert_to_tensor=True)
                    sims = util.cos_sim(emb_terms, emb_page)
                    avg_sim = float(sims.mean())
                    semantic_report = {"avg_similarity": round(avg_sim,3)}
                else:
                    semantic_report = {"avg_similarity": 0.0}
            except Exception as e:
                semantic_report = {"error": str(e)}
        else:
            st.warning("Sentence-transformers not installed. Install to enable semantic checks.")

    tech_score = score_technical(features)
    onpage_score = score_onpage(features)
    semantic_score = score_semantic(features)
    overall_score = composite_score(tech_score, onpage_score, semantic_score)

    features["tech_score"] = tech_score
    features["onpage_score"] = onpage_score
    features["semantic_score"] = semantic_score
    features["overall_score"] = overall_score

    recs = generate_recommendations(features)

    st.subheader("SEO Summary")
    left, right = st.columns([2,1])
    with left:
        st.metric("Overall SEO Score (0-100)", overall_score)
        df_break = pd.DataFrame({
            "Component": ["Technical", "On-Page", "Semantic/AEO"],
            "Score": [tech_score, onpage_score, semantic_score]
        })
        st.table(df_break)
        if semantic_report:
            st.write("Semantic report:", semantic_report)
    with right:
        st.write("Snapshot")
        st.write(f"Title: {features.get('title','-')}")
        st.write(f"Meta length: {features.get('meta_len',0)}")
        st.write(f"H1 count: {features.get('h1_count',0)}")
        st.write(f"Images: {features.get('img_count',0)} (alt ratio: {features.get('img_alt_ratio',0)})")
        st.write(f"Top terms: {', '.join([t for t,_ in features['top_terms'][:6]])}")

    st.subheader("Recommendations")
    for severity, txt in recs:
        if severity == "High":
            st.error(f"{severity}: {txt}")
        elif severity == "Medium":
            st.warning(f"{severity}: {txt}")
        else:
            st.info(f"{severity}: {txt}")

    with st.expander("Technical & Meta Details", expanded=True):
        st.json({
            "https": features["https"],
            "mobile_viewport": features["mobile_viewport"],
            "canonical": features["canonical"],
            "robots_ok": features["robots_ok"],
            "status_code_200": features["status_code_200"],
            "has_json_ld": features["has_json_ld"],
            "has_faq": features["has_faq"]
        })

    with st.expander("Content & Readability"):
        st.write(f"Flesch Reading Ease: {features['flesch']}")
        st.write(f"Word count: {features['word_count']}")
        st.write("Top terms (term,frequency):")
        st.write(features["top_terms"])
        st.code(text[:1000] + ("..." if len(text)>1000 else ""))

    with st.expander("Links & Images"):
        st.write(f"Internal links: {features['internal_links_count']}")
        st.write(f"External links: {features['external_links_count']}")
        st.table(pd.DataFrame({
            "image_count": [features["img_count"]],
            "images_with_alt": [int(features["img_alt_ratio"]*features["img_count"])],
            "img_alt_ratio": [features["img_alt_ratio"]]
        }))

    st.subheader("Export / Download")
    report = {
        "url": final_url,
        "scores": {"overall": overall_score, "technical": tech_score, "onpage": onpage_score, "semantic": semantic_score},
        "features": features,
        "recommendations": recs
    }
    st.download_button("Download JSON Report", data=json.dumps(report, indent=2), file_name="seo_report.json", mime="application/json")

    csv_rows = [{
        "url": final_url,
        "overall_score": overall_score,
        "tech_score": tech_score,
        "onpage_score": onpage_score,
        "semantic_score": semantic_score,
        "title": features.get("title",""),
        "meta_len": features.get("meta_len",0),
        "h1_count": features.get("h1_count",0),
        "img_count": features.get("img_count",0),
        "img_alt_ratio": features.get("img_alt_ratio",0),
        "flesch": features.get("flesch",0),
        "word_count": features.get("word_count",0)
    }]
    df_csv = pd.DataFrame(csv_rows)
    csv_buf = io.StringIO()
    df_csv.to_csv(csv_buf, index=False)
    st.download_button("Download CSV Summary", data=csv_buf.getvalue(), file_name="seo_summary.csv", mime="text/csv")

    st.success("Analysis complete.")

st.markdown("---")
st.markdown("**Notes:** Single-page analysis. For production, add full crawler, job queueing, persistent storage.")
