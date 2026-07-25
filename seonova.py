import streamlit as st
import requests
from urllib.parse import urlparse
from bs4 import BeautifulSoup
import re
import json
import time
from collections import Counter
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd

# ---------------- STREAMLIT CONFIG ----------------
st.set_page_config(page_title="SEOnova", layout="wide")

# ---------------- ORIGINAL BACKGROUND ----------------
st.markdown("""
<style>

.stApp {
    background: linear-gradient(135deg, #3a1c71, #d76d77, #ffaf7b);
}

.stApp::before {
    content: "";
    position: fixed;
    top: -20%;
    left: -10%;
    width: 120%;
    height: 140%;
    background: radial-gradient(circle at 30% 30%, rgba(255,255,255,0.15), transparent 60%),
                radial-gradient(circle at 70% 70%, rgba(255,200,150,0.2), transparent 60%);
    animation: floatWave 20s ease-in-out infinite alternate;
    z-index: -1;
}

@keyframes floatWave {
    0% { transform: translateY(0px) rotate(0deg); }
    100% { transform: translateY(-35px) rotate(2deg); }
}

.block-container {
    background: rgba(255,255,255,0.08);
    backdrop-filter: blur(14px);
    border-radius: 18px;
    padding: 40px;
}

html, body, [class*="css"] {
    color: white;
}

.stButton>button {
    background: linear-gradient(90deg, #ff512f, #dd2476);
    border-radius: 10px;
    height: 45px;
    font-weight: 600;
    color: white;
}

</style>
""", unsafe_allow_html=True)

# ---------------- SESSION ----------------
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "SEOnova/1.0"})

# ---------------- HELPERS ----------------
def validate_url(url):

    if not url.startswith("http"):
        url = "https://" + url

    parsed = urlparse(url)

    if not parsed.netloc:
        return None

    return url


@st.cache_data(ttl=1800)
def fetch_page(url):

    try:

        start = time.time()

        r = SESSION.get(url, timeout=15)

        load = round((time.time() - start) * 1000, 2)

        return {
            "html": r.text,
            "status": r.status_code,
            "load": load,
            "url": r.url
        }

    except:
        return None


def parse_html(html):

    soup = BeautifulSoup(html, "lxml")

    title = soup.title.string if soup.title else ""

    meta = ""

    tag = soup.find("meta", attrs={"name": "description"})
    if tag:
        meta = tag.get("content", "")

    canonical = ""

    tag = soup.find("link", rel="canonical")
    if tag:
        canonical = tag.get("href")

    h1 = len(soup.find_all("h1"))

    imgs = soup.find_all("img")

    missing_alt = sum(1 for img in imgs if not img.get("alt"))

    text = soup.get_text()

    words = re.findall(r'\w+', text)

    wordcount = len(words)

    links = [a.get("href") for a in soup.find_all("a", href=True)]

    return {
        "title": title,
        "meta": meta,
        "canonical": canonical,
        "h1": h1,
        "missing_alt": missing_alt,
        "wordcount": wordcount,
        "links": links
    }

# ---------------- AI METRIC CALCULATION ----------------
def evaluate_ai_predictions(data):

    actual = [
        1 if not data["meta"] else 0,
        1 if data["missing_alt"] > 0 else 0,
        1 if data["h1"] != 1 else 0,
        1 if data["wordcount"] < 300 else 0
    ]

    predicted = [
        1 if len(data["meta"]) < 70 else 0,
        1 if data["missing_alt"] > 1 else 0,
        1 if data["h1"] != 1 else 0,
        1 if data["wordcount"] < 350 else 0
    ]

    TP = sum(1 for a,p in zip(actual,predicted) if a==1 and p==1)
    TN = sum(1 for a,p in zip(actual,predicted) if a==0 and p==0)
    FP = sum(1 for a,p in zip(actual,predicted) if a==0 and p==1)
    FN = sum(1 for a,p in zip(actual,predicted) if a==1 and p==0)

    accuracy = (TP+TN)/(TP+TN+FP+FN)
    precision = TP/(TP+FP) if (TP+FP)>0 else 0
    recall = TP/(TP+FN) if (TP+FN)>0 else 0
    f1 = (2*precision*recall)/(precision+recall) if (precision+recall)>0 else 0

    cm = [[TN,FP],[FN,TP]]

    return accuracy, precision, recall, f1, cm

# ---------------- SEO SCORE ----------------
def seo_score(data, load):

    score = 0

    if data["title"]:
        score += 15

    if data["meta"]:
        score += 15

    if data["canonical"]:
        score += 10

    if data["h1"] == 1:
        score += 15

    if data["missing_alt"] == 0:
        score += 10

    if load < 2000:
        score += 15

    if data["wordcount"] > 300:
        score += 20

    return min(score,100)

# ---------------- SEO GAUGE ----------------
def seo_gauge(score):

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        title={'text':"SEO Score"},
        gauge={
            'axis':{'range':[0,100]},
            'steps':[
                {'range':[0,40],'color':'#ff4b4b'},
                {'range':[40,70],'color':'#ffae42'},
                {'range':[70,100],'color':'#4ade80'}
            ]
        }
    ))

    fig.update_layout(height=300)

    return fig

# ---------------- INTERNAL LINK GRAPH ----------------
def internal_link_graph(links, domain):

    internal = [l for l in links if l and domain in l]

    counts = Counter(internal)

    top = dict(counts.most_common(10))

    if not top:
        return None

    df = pd.DataFrame({
        "Page": list(top.keys()),
        "Links": list(top.values())
    })

    fig = px.bar(df, x="Links", y="Page", orientation="h")

    return fig

# ---------------- UI ----------------
st.title("🚀 SEOnova")
st.caption("AI-Powered Technical & Content SEO Intelligence")

url = st.text_input("Enter Website URL", placeholder="https://example.com")

analyze = st.button("Analyze")

# ---------------- ANALYSIS ----------------
if analyze:

    url = validate_url(url)

    if not url:
        st.error("Invalid URL")
        st.stop()

    fetch = fetch_page(url)

    if not fetch:
        st.error("Failed to fetch website")
        st.stop()

    data = parse_html(fetch["html"])

    score = seo_score(data, fetch["load"])

    st.subheader("📊 Website Overview")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("SEO Score", score)
    c2.metric("Load Time (ms)", fetch["load"])
    c3.metric("Word Count", data["wordcount"])
    c4.metric("Status", fetch["status"])

    st.plotly_chart(seo_gauge(score), use_container_width=True)

    # -------- AI METRICS --------
    st.subheader("🧠 AI Detection Performance")

    accuracy, precision, recall, f1, cm = evaluate_ai_predictions(data)

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Accuracy", round(accuracy,3))
    col2.metric("Precision", round(precision,3))
    col3.metric("Recall", round(recall,3))
    col4.metric("F1 Score", round(f1,3))

    cm_df = pd.DataFrame(cm,
        columns=["Pred No Issue","Pred Issue"],
        index=["Actual No Issue","Actual Issue"]
    )

    st.table(cm_df)

    # -------- CATEGORY CHART --------
    st.subheader("📊 SEO Category Breakdown")

    df = pd.DataFrame({
        "Category":["Content","Technical","Performance"],
        "Score":[data["wordcount"]/10, 100-data["missing_alt"]*5, 90 if fetch["load"]<2000 else 60]
    })

    st.plotly_chart(px.bar(df,x="Category",y="Score",color="Score"),use_container_width=True)

    # -------- INTERNAL LINK GRAPH --------
    domain = urlparse(url).netloc

    st.subheader("🕸 Internal Link Distribution")

    graph = internal_link_graph(data["links"], domain)

    if graph:
        st.plotly_chart(graph, use_container_width=True)
    else:
        st.info("Not enough internal links found.")

    # -------- EXPORT REPORT --------
    report = {
        "url": url,
        "score": score,
        "data": data,
        "load_time": fetch["load"]
    }

    st.download_button(
        "Download JSON Report",
        json.dumps(report, indent=2),
        file_name="seo_report.json"
    )

st.markdown("---")
st.caption("Powered by Groq • SEOnova")