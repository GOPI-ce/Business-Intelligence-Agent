"""
app.py  —  Streamlit BI Agent UI
Run: python -m streamlit run app.py
"""

import os
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="Monday.com BI Agent",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
[data-testid="stSidebar"] { background: #13151f; }
.trace-box {
    background: #0a1208;
    border-left: 3px solid #4ade80;
    border-radius: 6px;
    padding: 8px 14px;
    font-family: monospace;
    font-size: 12px;
    color: #4ade80;
    margin: 4px 0;
}
.badge-live  { background:#0d4a2a; color:#4ade80; padding:2px 10px; border-radius:12px; font-size:12px; font-weight:600; }
.badge-error { background:#4a0d10; color:#ff6b6b; padding:2px 10px; border-radius:12px; font-size:12px; font-weight:600; }
</style>
""", unsafe_allow_html=True)


def _env_ok() -> tuple[bool, list[str]]:
    missing = []
    for var in ("OPENROUTER_API_KEY", "MONDAY_API_KEY",
                "MONDAY_DEALS_BOARD_ID", "MONDAY_WO_BOARD_ID"):
        if not os.environ.get(var):
            missing.append(var)
    return len(missing) == 0, missing


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📊 BI Agent")
    st.caption("Monday.com · Claude 3.5 · OpenRouter")

    env_ok, missing_vars = _env_ok()
    if env_ok:
        st.markdown('<span class="badge-live">● Live</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="badge-error">● Config missing</span>', unsafe_allow_html=True)
        st.error(f"Set in .env: {', '.join(missing_vars)}")

    st.divider()
    st.subheader("Quick Queries")
    SUGGESTIONS = [
        "How's our overall pipeline looking?",
        "What's the Renewables sector performance?",
        "Show top 10 open deals by value",
        "How healthy is our AR and collections?",
        "Compare Mining vs Railways pipeline",
        "Which deals are in negotiation stage?",
        "What's our win rate by sector?",
        "Full business health summary",
    ]
    for s in SUGGESTIONS:
        if st.button(s, use_container_width=True, key=f"sug_{s[:20]}"):
            st.session_state["pending_input"] = s

    st.divider()
    st.subheader("Connected Boards")
    st.caption(f"📋 Deal Funnel — `{os.environ.get('MONDAY_DEALS_BOARD_ID', 'not set')}`")
    st.caption(f"📦 Work Orders — `{os.environ.get('MONDAY_WO_BOARD_ID', 'not set')}`")
    st.divider()
    st.caption("⚠️ All values masked. Live API calls — no caching.")

    if st.button("🗑️ Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()


# ── Session state ─────────────────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []

# ── Header ────────────────────────────────────────────────────────────────────
st.title("Monday.com Business Intelligence Agent")
st.caption("Ask founder-level questions about pipeline, revenue, sectors, and work orders. Live data from Monday.com.")

# ── Render history ────────────────────────────────────────────────────────────
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="👤" if msg["role"] == "user" else "🤖"):
        st.markdown(msg["content"])
        if msg.get("traces"):
            with st.expander(f"⚡ {len(msg['traces'])} live API call(s) — click to inspect", expanded=False):
                for trace in msg["traces"]:
                    st.markdown(f'<div class="trace-box">{trace}</div>', unsafe_allow_html=True)

# ── Input ─────────────────────────────────────────────────────────────────────
prefill     = st.session_state.pop("pending_input", None)
user_input  = st.chat_input("Ask a business question...", disabled=not env_ok) or prefill

if user_input:
    with st.chat_message("user", avatar="👤"):
        st.markdown(user_input)

    history = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.messages
    ] + [{"role": "user", "content": user_input}]

    st.session_state.messages.append({"role": "user", "content": user_input, "traces": []})

    with st.chat_message("assistant", avatar="🤖"):
        trace_placeholder = st.empty()
        text_placeholder  = st.empty()
        traces_collected  = []
        response_text     = ""

        try:
            from agent.bi_agent import BIAgent
            agent = BIAgent()
        except EnvironmentError as exc:
            st.error(str(exc))
            st.stop()

        with st.spinner("Calling Monday.com API..."):
            try:
                for chunk in agent.chat(history):
                    if chunk["type"] == "trace":
                        traces_collected.append(chunk["content"])
                        trace_html = "".join(
                            f'<div class="trace-box">{t}</div>' for t in traces_collected
                        )
                        trace_placeholder.markdown(trace_html, unsafe_allow_html=True)

                    elif chunk["type"] == "token":
                        response_text += chunk["content"]
                        text_placeholder.markdown(response_text + "▌")

                    elif chunk["type"] == "done":
                        text_placeholder.markdown(response_text)
                        trace_placeholder.empty()
                        if traces_collected:
                            with st.expander(
                                f"⚡ {len(traces_collected)} live API call(s) — click to inspect",
                                expanded=False,
                            ):
                                for t in traces_collected:
                                    st.markdown(f'<div class="trace-box">{t}</div>', unsafe_allow_html=True)

            except Exception as exc:
                response_text = f"❌ Agent error: {exc}"
                text_placeholder.markdown(response_text)

    st.session_state.messages.append({
        "role":    "assistant",
        "content": response_text,
        "traces":  traces_collected,
    })