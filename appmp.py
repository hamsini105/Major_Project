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
st.markdown("""
<style>

/* 🌌 Animated Gradient Background */
.stApp {
    background: linear-gradient(135deg, #0f2027, #203a43, #2c5364);
    background-size: 400% 400%;
    animation: gradientShift 12s ease infinite;
}

/* 🌊 Floating Glow Effect */
.stApp::before {
    content: "";
    position: fixed;
    top: -30%;
    left: -20%;
    width: 160%;
    height: 160%;
    background: radial-gradient(circle at 20% 30%, rgba(0,255,255,0.12), transparent 60%),
                radial-gradient(circle at 80% 70%, rgba(255,0,150,0.12), transparent 60%),
                radial-gradient(circle at 50% 50%, rgba(255,255,255,0.05), transparent 70%);
    animation: floatWave 25s ease-in-out infinite alternate;
    z-index: -1;
}

/* 🔄 Gradient Animation */
@keyframes gradientShift {
    0% { background-position: 0% 50%; }
    50% { background-position: 100% 50%; }
    100% { background-position: 0% 50%; }
}

/* 🌊 Floating Motion */
@keyframes floatWave {
    0% { transform: translateY(0px) rotate(0deg); }
    100% { transform: translateY(-40px) rotate(3deg); }
}

/* 🧊 Glassmorphism Container */
.block-container {
    background: rgba(255, 255, 255, 0.07);
    backdrop-filter: blur(18px);
    border-radius: 20px;
    padding: 40px;
    box-shadow: 0 8px 40px rgba(0,0,0,0.4);
}

/* ✨ Text Styling */
html, body, [class*="css"] {
    color: #ffffff;
    font-family: 'Segoe UI', sans-serif;
}

/* 🚀 Buttons */
.stButton>button {
    background: linear-gradient(90deg, #ff512f, #dd2476);
    border-radius: 12px;
    height: 45px;
    font-weight: 600;
    color: white;
    border: none;
    transition: all 0.3s ease;
}

.stButton>button:hover {
    transform: scale(1.05);
    box-shadow: 0 0 15px rgba(255, 81, 47, 0.6);
}

/* 📊 Metric Cards Glow */
[data-testid="metric-container"] {
    background: rgba(255,255,255,0.05);
    border-radius: 12px;
    padding: 10px;
    box-shadow: 0 0 10px rgba(255,255,255,0.05);
}

/* 🧾 Subheaders */
h2, h3 {
    color: #ffffff;
    letter-spacing: 0.5px;
}

</style>
""", unsafe_allow_html=True)
# ---------------- SESSION ----------------
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "SEOnova/1.0"})


# ---------------- GROQ AI ----------------
import time

def groq_chat_with_metrics(prompt):
    try:
        if "groq_key" not in st.secrets:
            return "Groq key missing.", None
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {st.secrets['groq_key']}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "llama-3.1-8b-instant",
            "messages": [
                {"role":"system","content":"You are an expert SEO auditor."},
                {"role":"user","content":prompt}
            ],
            "max_tokens":600,
            "stream": False   # important for measuring full response
        }
        # ⏱ Start timer (TTFT approx)
        start_time = time.time()
        r = requests.post(url, headers=headers, json=payload, timeout=40)
        end_time = time.time()
        response = r.json()["choices"][0]["message"]["content"]

        # ---------------- METRICS ----------------

        total_time = end_time - start_time   # total response time

        tokens = len(response.split())  # approximate tokens

        tps = tokens / total_time if total_time > 0 else 0

        ttft = total_time * 1000  # ms (approx since no streaming)

        tbt = (total_time / tokens) if tokens > 0 else 0

        metrics = {
            "TTFT_ms": round(ttft, 2),
            "TPS": round(tps, 2),
            "TBT_sec": round(tbt, 4)
        }

        return response, metrics

    except:
        return "AI failed", None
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

# ---------------- SEO GAUGE FUNCTION ----------------
def seo_gauge(score):

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number={'font': {'size': 60}},
        title={'text': "SEO Score"},

        gauge={
            'axis': {'range': [0, 100]},

            # ❌ Remove white arc (important)
            'bar': {'color': "rgba(0,0,0,0)"},

            # ✅ Color zones
            'steps': [
                {'range': [0, 40], 'color': "#ff4b4b"},   # Poor
                {'range': [40, 70], 'color': "#ffae42"},  # Average
                {'range': [70, 100], 'color': "#4ade80"}  # Good
            ]
        }
    ))

    fig.update_layout(
        height=320,
        margin=dict(t=40, b=0, l=0, r=0),
        paper_bgcolor="rgba(0,0,0,0)",
        font={'color': "white"}
    )

    return fig


# ---------------- DISPLAY GAUGE + LEGEND ----------------
def show_seo_score(score):
    col1, col2 = st.columns([2,1])
    with col1:
        st.plotly_chart(seo_gauge(score), width="stretch")
    with col2:
        st.markdown("""
        ### SEO Score Guide

        🔴 **0 – 40**  
        Poor SEO  

        🟠 **40 – 70**  
        Average SEO  

        🟢 **70 – 100**  
        Good SEO  
        """)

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

analyze = st.button("Analyze Website")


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
    # ---------------- CALL FUNCTION ----------------
    show_seo_score(score)
    # ---------------- AI PERFORMANCE METRICS ----------------
    st.subheader("🤖 AI Performance Metrics")

    # Create prompt AFTER data is available
    prompt = f"""
    Analyze SEO for this website:

    Title: {data['title']}
    Meta Description: {data['meta']}
    Wordcount: {data['wordcount']}
    H1 Count: {data['h1']}
    Missing ALT tags: {data['missing_alt']}
    SEO Score: {score}
    """
    # Call AI
    ai_response, metrics = groq_chat_with_metrics(prompt)
    # Show metrics
    if metrics:
        col1, col2, col3 = st.columns(3)

        col1.metric("TTFT (ms)", metrics["TTFT_ms"])
        col2.metric("TPS", metrics["TPS"])
        col3.metric("TBT (sec)", metrics["TBT_sec"])
    st.subheader("📊 Website Overview")

    c1,c2,c3,c4 = st.columns(4)

    c1.metric("SEO Score", score)
    c2.metric("Load Time (ms)", fetch["load"])
    c3.metric("Word Count", data["wordcount"])
    c4.metric("Status", fetch["status"])


    # ---------------- SEO CATEGORY CHART ----------------
    st.subheader("📊 SEO Category Breakdown")

    df = pd.DataFrame({
        "Category":["Content","Technical","Performance"],
        "Score":[data["wordcount"]/10, 100-data["missing_alt"]*5, 90 if fetch["load"]<2000 else 60]
    })

    st.plotly_chart(px.bar(df,x="Category",y="Score",color="Score"),use_container_width=True)


    # ---------------- AI RECOMMENDATIONS ----------------
    st.subheader("🚨 SEO Issues & Actions")

    issues = []

    # Meta description
    if not data["meta"]:
        issues.append(("Missing Meta Description", "Add a meta description (50–160 characters)"))
    elif len(data["meta"]) < 50:
        issues.append(("Short Meta Description", "Increase length to 50–160 characters"))

    # H1 tag
    if data["h1"] == 0:
        issues.append(("Missing H1 Tag", "Add one H1 tag to define page topic"))
    elif data["h1"] > 1:
        issues.append(("Multiple H1 Tags", "Use only one H1 tag"))

    # ALT tags
    if data["missing_alt"] > 0:
        issues.append(("Missing ALT Tags", f"Add ALT text to {data['missing_alt']} images"))

    # Content length
    if data["wordcount"] < 300:
        issues.append(("Low Content", "Increase content length to at least 300+ words"))

    # Display issues
    if issues:
        for issue, action in issues:
            st.error(f"❌ {issue}")
            st.info(f"👉 {action}")
    else:
        st.success("✅ No major SEO issues detected!")
    # ---------------- INTERNAL LINKS ----------------
    domain = urlparse(url).netloc

    st.subheader("🕸 Internal Link Distribution")

    graph = internal_link_graph(data["links"], domain)

    if graph:
        st.plotly_chart(graph, use_container_width=True)
    else:
        st.info("Not enough internal links found.")
    # ---------------- EXPORT REPORT ----------------
    report = {
        "url": url,
        "score": score,
        "load_time": fetch["load"],

        "seo_data": {
            "title": data["title"],
            "meta": data["meta"],
            "h1": data["h1"],
            "missing_alt": data["missing_alt"],
            "wordcount": data["wordcount"]
        },
        "issues": issues,
        "ai_analysis": ai_response.split("Action Plan")[0],

        "ai_metrics": metrics
    }
    st.download_button(
        "Download JSON Report",
        json.dumps(report, indent=2),
        file_name="seo_report.json"
    )
st.markdown("---")
st.caption("Powered by Groq • SEOnova")