
from pathlib import Path
import pandas as pd
import streamlit as st

from src.engine.marketplace_engine import MarketplaceEngine

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

st.set_page_config(
    page_title="Tutoring Marketplace",
    page_icon="🎓",
    layout="wide"
)

st.title("🎓 Online Tutoring Marketplace")
st.caption("AI-052-PS-103 | Session Matching & Tutor Payout Engine")

st.sidebar.title("Navigation")
page = st.sidebar.radio(
    "Select Page",
    ["Dashboard", "Tutors", "Students",
     "Session Matching", "Session Ledger",
     "Reliability Report", "Tutor Payouts"]
)

def run_demo():
    OUTPUT.mkdir(exist_ok=True)

    engine = MarketplaceEngine(
        db_path=OUTPUT / "marketplace.db",
        output_dir=OUTPUT
    )

    try:
        engine.init_db(reset=True)

        tutors = engine.register_tutors(DATA / "tutors.csv")
        students = engine.register_students(DATA / "students.csv")
        requests = engine.process_requests(DATA / "requests.csv")
        events = engine.process_events(DATA / "events.json")
        payouts = engine.calculate_payouts()
        reports = engine.generate_reports()

        return {
            "tutors": tutors,
            "students": students,
            "requests": requests,
            "events": events,
            "payouts": payouts,
            "reports": {
                key: str(value)
                for key, value in reports.items()
            }
        }
    finally:
        engine.close()


def show_csv(path):
    file = Path(path)

    if not file.exists():
        st.warning("Please run the demo first.")
        return

    try:
        df = pd.read_csv(file)
        st.dataframe(df, use_container_width=True)

        st.download_button(
            "Download CSV",
            data=file.read_bytes(),
            file_name=file.name,
            mime="text/csv"
        )
    except pd.errors.EmptyDataError:
        st.info("No records available.")


if st.button("▶ Run Complete Project Demo", type="primary"):
    try:
        with st.spinner("Running Python marketplace engine..."):
            st.session_state["result"] = run_demo()
        st.success("Project executed successfully!")
    except Exception as e:
        st.error(f"Execution failed: {e}")

result = st.session_state.get("result")

if page == "Dashboard":
    st.subheader("Project Dashboard")

    if result:
        a, b, c, d = st.columns(4)
        a.metric("Total Tutors", result["tutors"])
        b.metric("Total Students", result["students"])
        c.metric("Requests", result["requests"])
        d.metric("Payouts", result["payouts"])

        st.success("Marketplace pipeline completed.")
        st.write("Events processed:", result["events"])
    else:
        st.info("Click Run Complete Project Demo to start.")

    st.markdown("### Project Features")
    st.write("""
    - Tutor and student registration
    - Automated tutor matching
    - Session request processing
    - Cancellation and rescheduling
    - Reliability and rating tracking
    - Weekly tutor payout calculation
    - CSV report generation
    """)

elif page == "Tutors":
    st.subheader("Registered Tutors")
    show_csv(DATA / "tutors.csv")

elif page == "Students":
    st.subheader("Registered Students")
    show_csv(DATA / "students.csv")

elif page == "Session Matching":
    st.subheader("Session Matching Decisions")
    if result:
        show_csv(result["reports"]["match_decisions"])
    else:
        st.info("Run the demo first.")

elif page == "Session Ledger":
    st.subheader("Session Ledger")
    if result:
        show_csv(result["reports"]["session_ledger"])
    else:
        st.info("Run the demo first.")

elif page == "Reliability Report":
    st.subheader("Tutor Reliability Report")
    if result:
        show_csv(result["reports"]["reliability_report"])
    else:
        st.info("Run the demo first.")

elif page == "Tutor Payouts":
    st.subheader("Tutor Payout Statements")
    if result:
        show_csv(result["reports"]["payout_statements"])
    else:
        st.info("Run the demo first.")

st.divider()
st.caption("AI-052-PS-103 | Python + SQLite + Streamlit")
