import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import json
import os

st.set_page_config(page_title="Placement Intelligence Dashboard", layout="wide")

# API Base
API_URL = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")

@st.cache_data(ttl=60)
def fetch_stats():
    try:
        return requests.get(f"{API_URL}/leads/stats/summary", timeout=10).json()
    except (requests.RequestException, ValueError):
        return {}

@st.cache_data(ttl=60)
def fetch_leads():
    items = []
    page = 1
    try:
        while True:
            response = requests.get(
                f"{API_URL}/leads",
                params={"page": page, "page_size": 100},
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            batch = data.get("items", [])
            items.extend(batch)
            if not batch or len(items) >= data.get("total", 0):
                break
            page += 1
        return items
    except (requests.RequestException, ValueError):
        return []

@st.cache_data(ttl=60)
def fetch_contacts():
    try:
        return requests.get(f"{API_URL}/leads/contacts/list", timeout=10).json()
    except (requests.RequestException, ValueError):
        return []

@st.cache_data(ttl=60)
def fetch_health():
    try:
        return requests.get(f"{API_URL}/metrics/sources/health", timeout=10).json()
    except (requests.RequestException, ValueError):
        return []

@st.cache_data(ttl=60)
def fetch_runs():
    try:
        return requests.get(f"{API_URL}/metrics/runs", timeout=10).json()
    except (requests.RequestException, ValueError):
        return []

@st.cache_data(ttl=60)
def fetch_alerts():
    try:
        res = requests.get(f"{API_URL}/alerts", timeout=10)
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict) and "items" in data:
                return data["items"]
            return data
    except (requests.RequestException, ValueError):
        pass
    return []

def render_overview(leads, stats, contacts, health):
    st.header("Operational Overview")
    
    col1, col2, col3, col4 = st.columns(4)
    active_leads = [l for l in leads if l.get("temporal_status") == "ACTIVE_OPPORTUNITY"]
    
    hot_leads = [l for l in leads if l.get("temporal_status") == "HOT_OUTREACH_LEAD"]
    
    with col1:
        st.metric("Active Opportunities", len(active_leads))
    with col2:
        st.metric("Hot Outreach Leads", len(hot_leads))
    with col3:
        st.metric("Total Leads", stats.get("total_leads", 0))
    with col4:
        st.metric("Companies", len(set(l.get("company_name") for l in leads if l.get("company_name"))))
        
    st.markdown("---")
    col5, col6, col7, col8 = st.columns(4)
    verified_phones = len([c for c in contacts if c.get("status") == "VERIFIED"])
    no_phones = len(
        [
            lead
            for lead in leads
            if lead.get("contact_status")
            in ["NO_VERIFIED_PUBLIC_RECRUITMENT_PHONE", "CONTACT_DISCOVERY_INCOMPLETE"]
        ]
    )
    healthy_sources = len([s for s in health if s.get("health") == "HEALTHY"])
    failed_sources = len([s for s in health if s.get("health") in ["FAILED", "DEGRADED", "BLOCKED_OR_FORBIDDEN"]])
    
    with col5:
        st.metric("Verified Phones", verified_phones)
    with col6:
        st.metric("Unverified / No Phone", no_phones)
    with col7:
        st.metric("Healthy Sources", healthy_sources)
    with col8:
        st.metric("Failed/Degraded Sources", failed_sources)

@st.cache_data(ttl=60)
def fetch_outreach_companies():
    try:
        return requests.get(f"{API_URL}/outreach/companies", timeout=10).json()
    except (requests.RequestException, ValueError):
        return []


@st.cache_data(ttl=60)
def fetch_outreach_review():
    try:
        return requests.get(f"{API_URL}/outreach/review", timeout=10).json()
    except (requests.RequestException, ValueError):
        return []


def render_outreach_companies(companies, review):
    st.header("Outreach Companies")
    st.caption(
        "Companies from other colleges that hire CSE or ECE students. "
        "CTC is shown but is not used as a cutoff; missing branch data is not assumed."
    )
    st.markdown(f"[Open the card view]({API_URL}/ui)")

    if companies:
        rows = []
        for company in companies:
            drive = company.get("most_recent_drive") or {}
            rows.append(
                {
                    "Company": company.get("company"),
                    "CSE fit": company.get("cse_fit"),
                    "ECE fit": company.get("ece_fit"),
                    "Best CTC (LPA)": company.get("best_ctc_lpa"),
                    "Branches": ", ".join(company.get("branches") or []),
                    "Source colleges": ", ".join(company.get("source_colleges") or []),
                    "Drive date": drive.get("event_date"),
                    "Days since": drive.get("days_since_event"),
                    "Freshness": drive.get("freshness"),
                    "Contact status": company.get("contact_status"),
                    "Verified phones": ", ".join(
                        str(contact.get("phone"))
                        for contact in company.get("verified_contacts") or []
                        if contact.get("phone")
                    ),
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
    else:
        st.info("No companies found.")

    st.markdown(f"[Download outreach CSV]({API_URL}/outreach/companies/export)")

    with st.expander("Review list (missing branch data or non-target branches)"):
        if review:
            st.dataframe(pd.DataFrame(review), use_container_width=True)
        else:
            st.info("No review records.")


def render_active_opportunities(leads):
    st.header("Active Opportunities 🔴")
    if not leads:
        st.info("No active opportunities found.")
        return
        
    active_leads = [l for l in leads if l.get("temporal_status") == "ACTIVE_OPPORTUNITY"]
    
    if not active_leads:
        st.info("No active opportunities right now.")
        return
        
    df = pd.DataFrame(active_leads)
    
    # Filtering
    col1, col2, col3 = st.columns(3)
    with col1:
        company_filter = st.text_input("Filter by Company")
    with col2:
        role_filter = st.text_input("Filter by Role")
    with col3:
        status_filter = st.selectbox("Event Status", ["All"] + list(df['temporal_status'].dropna().unique()))
        
    if company_filter:
        df = df[df['company_name'].str.contains(company_filter, case=False, na=False)]
    if role_filter:
        df = df[df['role'].str.contains(role_filter, case=False, na=False)]
    if status_filter != "All":
        df = df[df['temporal_status'] == status_filter]
        
    display_df = df[['canonical_event_id', 'outreach_status', 'company_name', 'role', 'branches', 'ctc', 'event_date', 'registration_deadline', 'contact_status', 'target_fit']]
    
    st.dataframe(display_df.drop(columns=['canonical_event_id']), use_container_width=True)

    st.subheader("Event Detail & Evidence View")
    selected_id = st.selectbox("Select a Lead to view details and evidence:", df['canonical_event_id'].tolist(), format_func=lambda x: str(df[df['canonical_event_id']==x]['company_name'].values[0]) + " - " + str(df[df['canonical_event_id']==x]['role'].values[0]) if len(df[df['canonical_event_id']==x]) else x)
    
    if selected_id:
        lead_data = df[df['canonical_event_id'] == selected_id].iloc[0]
        st.write(f"**Company:** {lead_data.get('company_name', 'Unknown')}")
        st.write(f"**Role:** {lead_data.get('role', 'Unknown')}")
        st.write(f"**CTC:** {lead_data.get('ctc', 'Not available')}")
        st.write(f"**Branch Fit:** {lead_data.get('branches', 'Not available')}")
        st.write(f"**Event Date:** {lead_data.get('event_date', 'Unknown')}")
        st.write(f"**Contact Status:** {lead_data.get('contact_status', 'NO_VERIFIED_PUBLIC_RECRUITMENT_PHONE')}")
        
        with st.expander("Evidence Panel"):
            st.write("Source Lineage / Evidence:")
            lineage = lead_data.get("source_lineage", "{}")
            if isinstance(lineage, str):
                try:
                    st.json(json.loads(lineage))
                except (TypeError, json.JSONDecodeError):
                    st.text(lineage)
            else:
                st.json(lineage)

def render_hot_leads(leads):
    st.header("Hot Outreach Leads 🟠")
    hot_leads = [l for l in leads if l.get("temporal_status") == "HOT_OUTREACH_LEAD"]
    
    if not hot_leads:
        st.info("No hot outreach leads right now.")
        return
        
    df = pd.DataFrame(hot_leads)
    display_df = df[['company_name', 'role', 'branches', 'ctc', 'event_date', 'contact_status']]
    display_df.columns = ["Company", "Role", "Branch", "CTC", "Completed Date", "Contact Status"]
    st.dataframe(display_df, use_container_width=True)

def render_contact_intelligence(contacts):
    st.header("Contact Intelligence")
    if not contacts:
        st.info("No contact intelligence data.")
        return
        
    df = pd.DataFrame(contacts)
    st.dataframe(df, use_container_width=True)

def render_source_health(health):
    st.header("Source Health")
    if not health:
        st.info("No source health data.")
        return
        
    df = pd.DataFrame(health)
    
    st.subheader("Failed / Degraded Sources")
    failed_df = df[df['health'].isin(["FAILED", "DEGRADED", "BLOCKED_OR_FORBIDDEN"])]
    if not failed_df.empty:
        st.error(f"Found {len(failed_df)} failing or degraded sources.")
        st.dataframe(failed_df[['institution', 'health', 'stop_reason', 'last_failure']])
    else:
        st.success("No failing or degraded sources.")
        
    st.subheader("All Sources")
    st.dataframe(df[['institution', 'source_category', 'health', 'events_found', 'pages_visited']], use_container_width=True)

def render_run_history(runs):
    st.header("Run History")
    if not runs:
        st.info("No run history available.")
        return
        
    df = pd.DataFrame([{
        "Run ID": r.get("run_id"),
        "Started At": r.get("started_at"),
        "Status": r.get("terminal_status"),
        "Qualified": r.get("telemetry", {}).get("qualified_events", "N/A"),
        "Duration (s)": r.get("telemetry", {}).get("total_duration_seconds", "N/A")
    } for r in runs])
    
    st.dataframe(df, use_container_width=True)
    
    st.subheader("Latest Run Telemetry")
    st.json(runs[0].get("telemetry", {}))

def render_alerts(alerts):
    st.header("Alerts & Change Detection")
    if not alerts:
        st.info("No alerts found.")
        return
        
    df = pd.DataFrame(alerts)
    if not df.empty:
        if 'change_fingerprint' not in df.columns:
            df['change_fingerprint'] = 'N/A'
        display_df = df[['alert_type', 'priority', 'status', 'change_fingerprint', 'detected_at']]
        st.dataframe(display_df, use_container_width=True)

def render_export():
    st.header("Export Data")
    st.markdown("Download operational CSVs from the API.")
    st.markdown(f"[Download Active Opportunities]({API_URL}/leads/export/active_opportunities)")
    st.markdown(f"[Download Hot Outreach Leads]({API_URL}/leads/export/hot_outreach_leads)")
    st.markdown(f"[Download Companies]({API_URL}/leads/export/companies)")
    st.markdown(f"[Download Contacts/Phones]({API_URL}/leads/export/contacts)")
    st.markdown(f"[Download Run History]({API_URL}/leads/export/run_history)")

def main():
    st.title("Placement Intelligence Dashboard")

    stats = fetch_stats()
    leads = fetch_leads()
    contacts = fetch_contacts()
    health = fetch_health()
    runs = fetch_runs()
    alerts = fetch_alerts()
    outreach_companies = fetch_outreach_companies()
    outreach_review = fetch_outreach_review()

    tabs = st.tabs([
        "Overview",
        "Outreach Companies",
        "Active Opportunities",
        "Hot Outreach Leads",
        "Contact Intelligence",
        "Source Health",
        "Run History",
        "Alerts",
        "Export"
    ])

    with tabs[0]:
        render_overview(leads, stats, contacts, health)
    with tabs[1]:
        render_outreach_companies(outreach_companies, outreach_review)
    with tabs[2]:
        render_active_opportunities(leads)
    with tabs[3]:
        render_hot_leads(leads)
    with tabs[4]:
        render_contact_intelligence(contacts)
    with tabs[5]:
        render_source_health(health)
    with tabs[6]:
        render_run_history(runs)
    with tabs[7]:
        render_alerts(alerts)
    with tabs[8]:
        render_export()

if __name__ == "__main__":
    main()
