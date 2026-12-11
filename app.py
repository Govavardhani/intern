import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

from database import get_connection, init_database
from ai_assistant import chat_with_assistant

st.set_page_config(page_title="EquipEase | AI Booking", page_icon="🤖", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.6rem; max-width: 1250px;}
.hero {padding: 1.2rem 1.4rem; border-radius: 16px; background: linear-gradient(120deg,#14213d,#28527a); color: white; margin-bottom: 1rem;}
.hero p {color:#dbeafe; margin-bottom:0;}
.small-muted {color:#64748b;font-size:.9rem;}
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="hero"><h1>🤖 EquipEase</h1><p>AI-powered equipment booking and reservation assistant</p></div>', unsafe_allow_html=True)

# Secrets are configured locally in .streamlit/secrets.toml and in Streamlit Cloud.
try:
    database_url = st.secrets["DATABASE_URL"]
    openai_api_key = st.secrets["OPENAI_API_KEY"]
except Exception:
    st.error(
        "Secrets are missing. Create `.streamlit/secrets.toml` from "
        "`.streamlit/secrets.toml.example` and set `DATABASE_URL` and `OPENAI_API_KEY`."
    )
    st.stop()

try:
    init_database()
except Exception as exc:
    st.error(f"Could not initialize/connect to PostgreSQL: {exc}")
    st.stop()

with st.sidebar:
    st.header("Your profile")
    user_name = st.text_input("Name", value=st.session_state.get("user_name", "Guest User"))
    st.session_state["user_name"] = user_name.strip() or "Guest User"
    st.caption("Bookings are associated with this name in this demo. For production, add user authentication.")
    st.divider()
    page = st.radio("Navigate", ["AI Assistant", "Equipment Inventory", "Reservations", "Dashboard"])
    st.divider()
    st.caption("All availability and reservation records are read from PostgreSQL.")

def load_df(query, params=None):
    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)

if page == "AI Assistant":
    st.subheader("Chat with EquipEase")
    st.write("Ask to check availability, reserve equipment, view your bookings, modify a reservation, or cancel it.")
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = [{
            "role": "assistant",
            "content": f"Hello {st.session_state['user_name']}! What equipment would you like to book?"
        }]
    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input("Example: Is a projector available tomorrow from 10 AM to noon?")
    if prompt:
        st.session_state.chat_messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Checking the request..."):
                try:
                    answer = chat_with_assistant(
                        messages=st.session_state.chat_messages,
                        user_name=st.session_state["user_name"]
                    )
                except Exception as exc:
                    answer = f"Sorry, I could not complete that request. Details: `{exc}`"
                st.markdown(answer)
        st.session_state.chat_messages.append({"role": "assistant", "content": answer})

    if st.button("Clear conversation"):
        st.session_state.chat_messages = []
        st.rerun()

elif page == "Equipment Inventory":
    st.subheader("Equipment inventory")
    df = load_df("""
        SELECT equipment_id, equipment_name, category, quantity, status, description
        FROM equipment ORDER BY equipment_name
    """)
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption("Inventory is loaded directly from the equipment table.")

elif page == "Reservations":
    st.subheader("Reservations")
    scope = st.selectbox("Show", ["My reservations", "All reservations"])
    if scope == "My reservations":
        df = load_df("""
            SELECT r.booking_id, r.user_name, e.equipment_name, r.equipment_unit,
                   r.start_time, r.end_time, r.status
            FROM reservations r JOIN equipment e USING (equipment_id)
            WHERE lower(r.user_name) = lower(%s)
            ORDER BY r.start_time DESC
        """, (st.session_state["user_name"],))
    else:
        df = load_df("""
            SELECT r.booking_id, r.user_name, e.equipment_name, r.equipment_unit,
                   r.start_time, r.end_time, r.status
            FROM reservations r JOIN equipment e USING (equipment_id)
            ORDER BY r.start_time DESC
        """)
    st.dataframe(df, use_container_width=True, hide_index=True)

elif page == "Dashboard":
    st.subheader("Booking dashboard")
    metrics = load_df("""
        SELECT
          (SELECT COALESCE(SUM(quantity),0) FROM equipment WHERE status='Active') AS total_units,
          (SELECT COUNT(*) FROM reservations WHERE status='Confirmed') AS active_bookings,
          (SELECT COUNT(*) FROM reservations WHERE status='Cancelled') AS cancelled_bookings
    """).iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Equipment units", int(metrics["total_units"]))
    c2.metric("Confirmed reservations", int(metrics["active_bookings"]))
    c3.metric("Cancelled reservations", int(metrics["cancelled_bookings"]))

    availability = load_df("""
        SELECT e.equipment_name, e.quantity,
          COUNT(r.booking_id) FILTER (WHERE r.status='Confirmed'
            AND r.start_time <= now() AND r.end_time > now()) AS currently_booked,
          e.quantity - COUNT(r.booking_id) FILTER (WHERE r.status='Confirmed'
            AND r.start_time <= now() AND r.end_time > now()) AS currently_available
        FROM equipment e
        LEFT JOIN reservations r ON r.equipment_id=e.equipment_id
        WHERE e.status='Active'
        GROUP BY e.equipment_id
        ORDER BY e.equipment_name
    """)
    st.markdown("#### Current equipment availability")
    st.dataframe(availability, use_container_width=True, hide_index=True)

    recent = load_df("""
        SELECT r.booking_id, r.user_name, e.equipment_name, r.start_time, r.end_time, r.status
        FROM reservations r JOIN equipment e USING (equipment_id)
        ORDER BY r.booking_id DESC LIMIT 10
    """)
    st.markdown("#### Recent reservations")
    st.dataframe(recent, use_container_width=True, hide_index=True)

st.markdown("---")
st.markdown('<p class="small-muted">EquipEase • Streamlit + OpenAI tool calling + PostgreSQL</p>', unsafe_allow_html=True)
