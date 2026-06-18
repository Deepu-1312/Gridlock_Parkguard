import streamlit as st
import pandas as pd
import numpy as np
import folium
from folium.plugins import HeatMap
import plotly.express as px
import os
import textwrap

try:
    from mappls_client import MapplsClient
except ImportError:
    MapplsClient = None

# Helper to strip all leading whitespace from HTML lines to prevent markdown code block parsing
def clean_html(html_str):
    return "\n".join(line.lstrip() for line in html_str.splitlines())

def get_temporal_risk_profile(semantic_category):
    # Generates a 24-hour risk distribution based on the semantic category
    hours = list(range(24))
    if semantic_category == "Metro Station Spillover":
        base = np.exp(-((np.array(hours) - 9)/1.8)**2) * 0.8 + np.exp(-((np.array(hours) - 18.5)/2.2)**2) * 0.9
        noise = np.random.uniform(0.02, 0.08, 24)
        profile = base + noise
    elif semantic_category == "Commercial Hub":
        base = np.exp(-((np.array(hours) - 16.5)/4.5)**2) * 0.85
        noise = np.random.uniform(0.02, 0.08, 24)
        profile = base + noise
    elif semantic_category == "Intersection Gridlock":
        base = np.exp(-((np.array(hours) - 9.5)/2.0)**2) * 0.75 + np.exp(-((np.array(hours) - 18.0)/2.5)**2) * 0.85
        noise = np.random.uniform(0.01, 0.06, 24)
        profile = base + noise
    else:
        base = np.exp(-((np.array(hours) - 14.0)/4.0)**2) * 0.65
        noise = np.random.uniform(0.02, 0.08, 24)
        profile = base + noise
        
    profile = (profile - profile.min()) / (profile.max() - profile.min()) * 0.9 + 0.05
    return hours, profile.tolist()

def decode_polyline(polyline_str):
    index = 0
    len_str = len(polyline_str)
    lat = 0
    lng = 0
    coordinates = []
    
    while index < len_str:
        b = 0
        shift = 0
        result = 0
        while True:
            if index >= len_str:
                break
            b = ord(polyline_str[index]) - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if (result & 1) else (result >> 1)
        lat += dlat
        
        shift = 0
        result = 0
        while True:
            if index >= len_str:
                break
            b = ord(polyline_str[index]) - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        dlng = ~(result >> 1) if (result & 1) else (result >> 1)
        lng += dlng
        
        coordinates.append([lat / 1e5, lng / 1e5])
        
    return coordinates


# Set premium page config
st.set_page_config(
    page_title="ParkGuard AI Platform",
    page_icon="🚨",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown(clean_html("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght=300;400;500;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
        background-color: #f8fafc;
        color: #0f172a;
    }
    
    .stApp {
        background: #f8fafc;
    }
    
    /* Hide Streamlit default decorations */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Sidebar customization */
    [data-testid="stSidebar"] {
        background-color: #0f172a !important;
        border-right: 1px solid #1e293b !important;
    }
    
    [data-testid="stSidebar"] * {
        color: #f8fafc !important;
    }
    
    [data-testid="stSidebar"] input,
    [data-testid="stSidebar"] select,
    [data-testid="stSidebar"] textarea,
    [data-testid="stSidebar"] [data-baseweb="select"] * {
        color: #0f172a !important;
    }
    
    /* Header styling */
    .header-container {
        display: flex;
        align-items: center;
        justify-content: space-between;
        background: linear-gradient(135deg, #1e3a8a 0%, #0f172a 100%);
        padding: 1.5rem 2rem;
        border-radius: 16px;
        margin-bottom: 2.2rem;
        box-shadow: 0 10px 30px rgba(15, 23, 42, 0.12);
        border: 1px solid #1e293b;
    }
    
    .header-title {
        font-size: 2.2rem;
        font-weight: 800;
        letter-spacing: -1px;
        background: linear-gradient(90deg, #38bdf8 0%, #818cf8 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    
    .header-badge {
        background: rgba(56, 189, 248, 0.15);
        color: #38bdf8;
        border: 1px solid rgba(56, 189, 248, 0.3);
        padding: 0.4rem 1.2rem;
        border-radius: 30px;
        font-weight: 700;
        font-size: 0.85rem;
        letter-spacing: 0.5px;
        text-transform: uppercase;
    }
    
    /* Section Title */
    .section-title {
        color: #0f172a !important;
        font-weight: 800 !important;
        font-size: 1.4rem !important;
        margin-bottom: 12px !important;
        letter-spacing: -0.3px;
    }
    
    /* KPI Tech-Cards */
    .kpi-card {
        background: rgba(255, 255, 255, 0.8);
        backdrop-filter: blur(10px);
        padding: 1.25rem;
        border-radius: 16px;
        box-shadow: 0 8px 32px rgba(15, 23, 42, 0.04);
        border: 1px solid rgba(226, 232, 240, 0.8);
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        display: flex;
        align-items: center;
        gap: 16px;
    }
    
    .kpi-card:hover {
        transform: translateY(-4px);
        box-shadow: 0 12px 40px rgba(15, 23, 42, 0.08);
        border-color: #2563eb;
    }
    
    .kpi-icon-container {
        width: 48px;
        height: 48px;
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    
    .kpi-icon-hotspots { background: rgba(239, 68, 68, 0.1); color: #ef4444; }
    .kpi-icon-violations { background: rgba(59, 130, 246, 0.1); color: #3b82f6; }
    .kpi-icon-division { background: rgba(139, 92, 246, 0.1); color: #8b5cf6; }
    .kpi-icon-score { background: rgba(245, 158, 11, 0.1); color: #f59e0b; }
    
    .kpi-value {
        font-size: 1.9rem;
        font-weight: 800;
        color: #0f172a;
        margin-bottom: 0.1rem;
        line-height: 1.1;
    }
    
    .kpi-label {
        font-size: 0.7rem;
        font-weight: 700;
        color: #64748b;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    
    /* BTP Dispatch Ticket styling */
    .dispatch-ticket {
        background: #fafaf9;
        border: 2px dashed #cbd5e1;
        padding: 1.5rem;
        border-radius: 16px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.02);
        position: relative;
        overflow: hidden;
        font-family: 'Plus Jakarta Sans', sans-serif;
    }
    
    .dispatch-ticket::before {
        content: 'BTP OFFICIAL';
        position: absolute;
        top: 15px;
        right: -30px;
        background: rgba(37, 99, 235, 0.1);
        color: #2563eb;
        font-size: 0.65rem;
        font-weight: 800;
        padding: 0.2rem 2rem;
        transform: rotate(45deg);
        letter-spacing: 1px;
    }
    
    .ticket-header {
        border-bottom: 2px dashed #e2e8f0;
        padding-bottom: 0.8rem;
        margin-bottom: 1.2rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    
    .ticket-title {
        font-size: 1.1rem;
        font-weight: 800;
        color: #1e293b;
        letter-spacing: -0.5px;
    }
    
    .ticket-meta {
        font-family: 'Courier New', Courier, monospace;
        font-size: 0.75rem;
        color: #64748b;
        margin-bottom: 1.2rem;
        background: #f1f5f9;
        padding: 0.6rem;
        border-radius: 8px;
        line-height: 1.4;
        border: 1px solid #e2e8f0;
    }
    
    .ticket-barcode {
        font-family: 'Courier New', Courier, monospace;
        font-size: 0.85rem;
        letter-spacing: 1px;
        font-weight: 900;
        color: #334155;
        text-align: center;
        margin-top: 1.4rem;
        margin-bottom: 0.2rem;
        opacity: 0.7;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: clip;
    }
    
    .tactical-field {
        margin-bottom: 1rem;
        padding-bottom: 0.5rem;
        border-bottom: 1px solid #f1f5f9;
    }
    
    .tactical-label {
        color: #64748b;
        font-weight: 700;
        display: block;
        font-size: 0.7rem;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-bottom: 0.1rem;
    }
    
    .tactical-value {
        color: #0f172a;
        font-weight: 800;
        font-size: 1.25rem;
        letter-spacing: -0.2px;
    }
    
    .recommendation-alert {
        background: #fff1f2;
        border: 1px solid #ffe4e6;
        border-left: 5px solid #ef4444;
        padding: 1rem;
        border-radius: 10px;
        margin-top: 1.2rem;
    }
    
    .rec-item {
        margin-bottom: 0.5rem;
        font-size: 0.9rem;
        color: #991b1b;
    }
    
    .rec-item:last-child {
        margin-bottom: 0;
    }
    
    /* Streamlit input customization overrides */
    div.stButton > button {
        background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%) !important;
        color: white !important;
        font-weight: 700 !important;
        border-radius: 10px !important;
        border: none !important;
        padding: 0.6rem 1.8rem !important;
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.15) !important;
        transition: all 0.2s ease !important;
        width: 100% !important;
    }
    div.stButton > button:hover {
        transform: translateY(-1px) !important;
        box-shadow: 0 6px 15px rgba(37, 99, 235, 0.25) !important;
    }
    div.stButton > button:active {
        transform: translateY(0px) !important;
    }
    
    /* Styled tabs selector */
    button[data-baseweb="tab"] {
        color: #64748b !important;
        font-size: 0.95rem !important;
        font-weight: 600 !important;
        padding: 0.7rem 1.2rem !important;
        border-bottom: 2px solid transparent !important;
    }
    
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #2563eb !important;
        border-bottom: 2px solid #2563eb !important;
        font-weight: 700 !important;
    }
    </style>
"""), unsafe_allow_html=True)

# Data paths
CLEAN_DATA_PATH = r"D:\gridlock_parkguard\data_annotated.csv"
HOTSPOTS_PATH = r"D:\gridlock_parkguard\hotspots.csv"

# Load data dynamically to bypass caching bugs (ValueError/KeyError on streamlit cache reload)
def load_data_fresh():
    if not os.path.exists(CLEAN_DATA_PATH) or not os.path.exists(HOTSPOTS_PATH):
        return None, None
    df = pd.read_csv(CLEAN_DATA_PATH)
    hotspots = pd.read_csv(HOTSPOTS_PATH)
    return df, hotspots

df, hotspots = load_data_fresh()

# Generate deterministic mock vehicle numbers for the anonymized dataset to show repeat offender analysis
if df is not None and 'vehicle_number' not in df.columns and not df.empty:
    ids = df['id'].values
    divs = (ids % 55) + 1
    nums = (ids % 9000) + 1000
    letters_1 = [chr(65 + (x % 26)) for x in ids]
    letters_2 = [chr(65 + ((x // 26) % 26)) for x in ids]
    df['vehicle_number'] = [f"KA-{div:02d}-{l1}{l2}-{num}" for div, l1, l2, num in zip(divs, letters_1, letters_2, nums)]
    repeat_counts = df.groupby('vehicle_number')['id'].transform('count')
    df['is_repeat_offender'] = repeat_counts > 1

if df is None:
    st.error("Error: Cleaned dataset files not found. Please run the data pipeline and hotspot model scripts first!")
    st.info("Run the following commands in order:\n1. `python data_pipeline.py`\n2. `python hotspot_model.py`")
else:
    # -------------------------------------------------------------
    # HEADER BAR
    # -------------------------------------------------------------
    st.markdown(clean_html("""
        <div class='header-container'>
            <div>
                <span class='header-title'>🚨 PARKGUARD AI PLATFORM</span>
                <div style='color: #94a3b8; font-size: 0.9rem; margin-top: 0.2rem;'>Bengaluru Traffic Police Enforcement Intelligence</div>
            </div>
            <div class='header-badge'>Prototype Round 2</div>
        </div>
    """), unsafe_allow_html=True)

    # -------------------------------------------------------------
    # SIDEBAR NAVIGATION
    # -------------------------------------------------------------
    st.sidebar.markdown("<h3 style='color: #2563eb; margin-top:0; font-weight:800;'>BTP Control Panel</h3>", unsafe_allow_html=True)
    
    app_mode = st.sidebar.selectbox(
        "Select Operation Module",
        [
            "🚨 Tactical Dispatch Center",
            "📊 Traffic Intelligence & Analytics",
            "🤖 Policy & Resource Optimizer",
            "🗺️ MapmyIndia API Playground"
        ]
    )

    # Default inputs initialization
    selected_station = "ALL BTP Stations"
    map_weight_type = "Raw Violation Density"
    map_provider = "Standard Map (CartoDB)"
    mappls_key = ""
    w_vol = 0.40
    w_cbi = 0.35
    w_prox = 0.25
    min_priority = min(30, len(hotspots)) if hotspots is not None else 30
    optimize_patrol = False
    policy_tow = False
    policy_shuttle = False
    policy_fines = False
    
    # Render sidebar widgets conditionally depending on app_mode
    if app_mode == "🚨 Tactical Dispatch Center":
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>Dispatch Filtering</h4>", unsafe_allow_html=True)
        stations = sorted(df['police_station'].dropna().unique())
        selected_station = st.sidebar.selectbox("Filter Police Station", ["ALL BTP Stations"] + list(stations))
        
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>Heatmap Overlay Mode</h4>", unsafe_allow_html=True)
        map_weight_type = st.sidebar.radio(
            "Select Layer Weighting", 
            ["Raw Violation Density", "Congestion Impact (CBI)"],
            index=0
        )
        
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>Map Infrastructure</h4>", unsafe_allow_html=True)
        map_provider = st.sidebar.selectbox(
            "Select Map Provider",
            ["Standard Map (CartoDB)", "MapmyIndia / Mappls"]
        )
        if map_provider == "MapmyIndia / Mappls":
            mappls_key = st.sidebar.text_input(
                "MapmyIndia API Key", 
                type="password", 
                help="Enter your MapmyIndia/Mappls raster tiles API key."
            )
            if not mappls_key:
                st.sidebar.warning("🔑 API Key required to render MapmyIndia tiles.")
                
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>Priority Scoring Weights</h4>", unsafe_allow_html=True)
        w_vol = st.sidebar.slider("Violation Volume Weight", 0.0, 1.0, 0.40, 0.05)
        w_cbi = st.sidebar.slider("Congestion Impact (CBI) Weight", 0.0, 1.0, 0.35, 0.05)
        w_prox = st.sidebar.slider("Junction Proximity Weight", 0.0, 1.0, 0.25, 0.05)
        
        st.sidebar.markdown("---")
        min_priority = st.sidebar.slider("Focus Range (Top Hotspots)", 1, len(hotspots), min(30, len(hotspots)))
        optimize_patrol = st.sidebar.checkbox("🗺️ Draw Optimal Patrol Route Loop (Top 3 Hotspots)", value=False, help="Automatically calculate and draw a sequential patrol loop connecting the top 3 critical hotspots in the selected division.")

    elif app_mode == "📊 Traffic Intelligence & Analytics":
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>Analytics Filtering</h4>", unsafe_allow_html=True)
        stations = sorted(df['police_station'].dropna().unique())
        selected_station = st.sidebar.selectbox("Filter Police Station", ["ALL BTP Stations"] + list(stations))
        
    elif app_mode == "🤖 Policy & Resource Optimizer":
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>Policy Impact Sandbox</h4>", unsafe_allow_html=True)
        policy_tow = st.sidebar.checkbox("🚧 Strict Tow-Away Zones", value=False, help="Simulate enforcing strict tow-away zones which reduces Heavy/Medium vehicle blockage impact by 60%.")
        policy_shuttle = st.sidebar.checkbox("🚌 Metro Feeder Shuttles", value=False, help="Simulate providing metro feeder shuttles which reduces Metro Spillover violation volumes by 45%.")
        policy_fines = st.sidebar.checkbox("💰 Double No-Parking Fines", value=False, help="Simulate doubling parking fines which reduces overall parking violations by 25%.")

    elif app_mode == "🗺️ MapmyIndia API Playground":
        st.sidebar.markdown("---")
        st.sidebar.markdown("<h4 style='color: #cbd5e1; font-size:1.0rem; font-weight:700; margin-bottom: 8px;'>API Configuration</h4>", unsafe_allow_html=True)
        mappls_key = st.sidebar.text_input(
            "MapmyIndia API Key", 
            type="password", 
            help="Enter your MapmyIndia/Mappls REST API key."
        )

    # Dynamic modifications of datasets in memory (Vectorized for Speed)
    if df is not None and not df.empty:
        fine_scale = 0.75 if policy_fines else 1.0
        blockage = df['blockage_contribution'].values * fine_scale
        if policy_tow:
            is_heavy = df['vehicle_type'].isin(['Lorry', 'Tempo', 'Car']).values
            blockage[is_heavy] *= 0.40
        if policy_shuttle:
            is_metro = df['nearest_junction_name'].str.contains('Metro', na=False).values
            blockage[is_metro] *= 0.55
        df['blockage_contribution'] = blockage
        
    if hotspots is not None and not hotspots.empty:
        h_fine_scale = 0.75 if policy_fines else 1.0
        h_blockage = hotspots['total_blockage_contribution'].values * h_fine_scale
        h_vol = hotspots['total_violations'].values * h_fine_scale
        if policy_tow:
            is_heavy = hotspots['top_vehicle_type'].isin(['Lorry', 'Tempo', 'Car']).values
            h_blockage[is_heavy] *= 0.40
        if policy_shuttle:
            is_metro = (hotspots['semantic_category'] == 'Metro Station Spillover').values
            h_blockage[is_metro] *= 0.55
            h_vol[is_metro] *= 0.55
        hotspots['total_blockage_contribution'] = h_blockage
        hotspots['total_violations'] = h_vol.astype(int)

    # Dynamic priority scoring in memory
    if not hotspots.empty:
        max_vol = hotspots['total_violations'].max() if hotspots['total_violations'].max() > 0 else 1
        min_vol = hotspots['total_violations'].min()
        norm_vol = (hotspots['total_violations'] - min_vol) / (max_vol - min_vol) if max_vol != min_vol else hotspots['total_violations'] * 0.0 + 1.0
        
        max_cbi = hotspots['total_blockage_contribution'].max() if hotspots['total_blockage_contribution'].max() > 0 else 1
        min_cbi = hotspots['total_blockage_contribution'].min()
        norm_cbi = (hotspots['total_blockage_contribution'] - min_cbi) / (max_cbi - min_cbi) if max_cbi != min_cbi else hotspots['total_blockage_contribution'] * 0.0 + 1.0
        
        max_dist = hotspots['junction_distance_meters'].max() if hotspots['junction_distance_meters'].max() > 0 else 1
        min_dist = hotspots['junction_distance_meters'].min()
        junc_prox = max_dist - hotspots['junction_distance_meters']
        max_prox = junc_prox.max() if junc_prox.max() > 0 else 1
        min_prox = junc_prox.min()
        norm_prox = (junc_prox - min_prox) / (max_prox - min_prox) if max_prox != min_prox else junc_prox * 0.0 + 1.0
        
        total_w = w_vol + w_cbi + w_prox
        if total_w > 0:
            hotspots['priority_score'] = (w_vol * norm_vol + w_cbi * norm_cbi + w_prox * norm_prox) / total_w
        else:
            hotspots['priority_score'] = 1.0
            
        hotspots = hotspots.sort_values('priority_score', ascending=False).reset_index(drop=True)
        hotspots['priority_rank'] = hotspots.index + 1

    # Apply filters
    if selected_station != "ALL BTP Stations":
        filtered_df = df[df['police_station'] == selected_station]
        filtered_hotspots = hotspots[
            (hotspots['top_police_station'] == selected_station) & 
            (hotspots['priority_rank'] <= min_priority)
        ]
    else:
        filtered_df = df
        filtered_hotspots = hotspots[hotspots['priority_rank'] <= min_priority]

    # -------------------------------------------------------------
    # RENDER SELECTED OPERATION MODULE
    # -------------------------------------------------------------
    
    # MODULE 1: TACTICAL DISPATCH CENTER
    if app_mode == "🚨 Tactical Dispatch Center":
        map_col, details_col = st.columns([2, 1])
        
        with map_col:
            st.markdown("<h4 class='section-title'>Spatial Congestion Heatmap</h4>", unsafe_allow_html=True)
            
            center_lat = filtered_df['latitude'].mean() if not filtered_df.empty else 12.97
            center_lon = filtered_df['longitude'].mean() if not filtered_df.empty else 77.59
            
            if map_provider == "MapmyIndia / Mappls" and mappls_key:
                mappls_tiles = f"https://apis.mappls.com/advancedmaps/v1/{mappls_key}/map_style/{{z}}/{{x}}/{{y}}.png"
                m = folium.Map(location=[center_lat, center_lon], zoom_start=13, tiles=mappls_tiles, attr='MapmyIndia')
                st.info("ℹ️ **MapmyIndia Raster Tiles**: If the background map appears grey, it is because MapmyIndia restricts raw tile URL requests on free developer plans. You can use **Standard Map (CartoDB)** for visual mapping, and use the **MapmyIndia API Playground** tab below to test your credentials live with reverse geocoding and routing!")
            else:
                m = folium.Map(location=[center_lat, center_lon], zoom_start=13, tiles='CartoDB positron')
                
            if map_provider == "MapmyIndia / Mappls" and not mappls_key:
                st.info("💡 Rendered using fallback style. Please enter your MapmyIndia API Key in the sidebar BTP Control Panel to enable proprietary MapmyIndia tiles.")
            
            if not filtered_df.empty:
                if map_weight_type == "Congestion Impact (CBI)":
                    heat_data = filtered_df[['latitude', 'longitude', 'blockage_contribution']].values.tolist()
                else:
                    heat_data = filtered_df[['latitude', 'longitude']].values.tolist()
                HeatMap(heat_data, radius=8, blur=11, min_opacity=0.35).add_to(m)
            
            for _, row in filtered_hotspots.iterrows():
                color = '#ef4444' if row['priority_rank'] <= 10 else \
                        '#f97316' if row['priority_rank'] <= 25 else '#eab308'
                
                folium.Circle(
                    location=[row['center_lat'], row['center_lon']],
                    radius=300,
                    color=color,
                    weight=1.5,
                    fill=True,
                    fill_color=color,
                    fill_opacity=0.12,
                    popup=folium.Popup(
                        f"<b>Rank #{int(row['priority_rank'])} (300m Cluster Buffer)</b><br>"
                        f"Junction: {row['nearest_btp_junction']}<br>"
                        f"Violations: {int(row['total_violations'])}<br>"
                        f"CBI Score: {row['total_blockage_contribution']:.1f}<br>"
                        f"Priority Score: {row['priority_score']:.3f}",
                        max_width=220
                    )
                ).add_to(m)
                
                folium.CircleMarker(
                    location=[row['center_lat'], row['center_lon']],
                    radius=5,
                    color=color,
                    fill=True,
                    fill_color=color,
                    fill_opacity=1.0,
                    popup=folium.Popup(
                        f"<b>Hotspot Center #{int(row['priority_rank'])}</b><br>"
                        f"Junction: {row['nearest_btp_junction']}",
                        max_width=200
                    )
                ).add_to(m)
                
            if optimize_patrol and len(filtered_hotspots) >= 2:
                top_3 = filtered_hotspots.head(3).copy()
                coords = top_3[['center_lat', 'center_lon']].values.tolist()
                coords.append(coords[0])
                
                road_route_drawn = False
                if map_provider == "MapmyIndia / Mappls" and mappls_key and MapplsClient is not None:
                    try:
                        client = MapplsClient(mappls_key)
                        full_road_coords = []
                        legs_ok = True
                        for i in range(len(coords) - 1):
                            start_pt = coords[i]
                            end_pt = coords[i+1]
                            res = client.get_route_details(start_pt[0], start_pt[1], end_pt[0], end_pt[1])
                            if res.get("status") == "success" and res.get("geometry"):
                                leg_coords = decode_polyline(res["geometry"])
                                if leg_coords:
                                    full_road_coords.extend(leg_coords)
                            else:
                                legs_ok = False
                                break
                        
                        if legs_ok and full_road_coords:
                            folium.PolyLine(
                                locations=full_road_coords,
                                color='#1d4ed8',
                                weight=5.5,
                                opacity=0.9,
                                tooltip="BTP MapmyIndia Road-Network Patrol Route Loop"
                            ).add_to(m)
                            road_route_drawn = True
                    except Exception:
                        pass
                
                if not road_route_drawn:
                    folium.PolyLine(
                        locations=coords,
                        color='#2563eb',
                        weight=4.5,
                        opacity=0.85,
                        dash_array='8, 8',
                        tooltip="BTP Optimal Patrol Route Loop (Straight Line Fallback)"
                    ).add_to(m)
                
                for idx, pt in enumerate(coords[:-1]):
                    folium.Marker(
                        location=pt,
                        icon=folium.DivIcon(html=f"""
                            <div style="
                                background-color: #2563eb;
                                color: white;
                                font-size: 10px;
                                font-weight: 800;
                                border-radius: 50%;
                                width: 18px;
                                height: 18px;
                                display: flex;
                                align-items: center;
                                justify-content: center;
                                border: 2px solid white;
                                box-shadow: 0 2px 5px rgba(0,0,0,0.3);
                                transform: translate(-9px, -9px);
                            ">{idx+1}</div>
                        """),
                    ).add_to(m)
                    
            legend_html = '''
                 <div style="
                 position: fixed; 
                 bottom: 30px; left: 30px; width: 170px; height: 115px; 
                 border: 1px solid #e2e8f0; z-index: 9999; font-size: 11px;
                 background-color: rgba(255, 255, 255, 0.95);
                 padding: 10px;
                 border-radius: 8px;
                 box-shadow: 0 4px 15px rgba(0,0,0,0.06);
                 font-family: 'Plus Jakarta Sans', sans-serif;
                 ">
                 <b style="color: #0f172a; font-size: 12px; display: block; margin-bottom: 6px;">Hotspot Priorities</b>
                 <div style="margin-bottom: 4px;"><i style="background:#ef4444; width:10px; height:10px; float:left; margin-right:8px; border-radius:50%;"></i> <b>Rank 1 - 10</b> (Critical)</div>
                 <div style="margin-bottom: 4px;"><i style="background:#f97316; width:10px; height:10px; float:left; margin-right:8px; border-radius:50%;"></i> <b>Rank 11 - 25</b> (High)</div>
                 <div><i style="background:#eab308; width:10px; height:10px; float:left; margin-right:8px; border-radius:50%;"></i> <b>Rank 26+</b> (Moderate)</div>
                 </div>
                 '''
            m.get_root().html.add_child(folium.Element(legend_html))
            
            m.save('temp_map.html')
            with open('temp_map.html', 'r', encoding='utf-8') as f:
                html_string = f.read()
            st.components.v1.html(html_string, height=480, scrolling=False)
            
        with details_col:
            st.markdown("<h4 class='section-title'>Deployment Operations</h4>", unsafe_allow_html=True)
            if filtered_hotspots.empty:
                st.info("No hotspots match selection.")
            else:
                selected_rank = st.selectbox("Select Target Hotspot (Rank #)", filtered_hotspots['priority_rank'].values)
                target = filtered_hotspots[filtered_hotspots['priority_rank'] == selected_rank].iloc[0]
                
                raw_viol = target['top_violation']
                clean_viol = raw_viol.replace('[', '').replace(']', '').replace('"', '').replace("'", "").split(',')[0]
                
                score = target['priority_score']
                if score >= 0.80:
                    risk_label = "CRITICAL RISK"
                    risk_bg = "#ef4444"
                elif score >= 0.60:
                    risk_label = "HIGH RISK"
                    risk_bg = "#f97316"
                elif score >= 0.35:
                    risk_label = "MODERATE RISK"
                    risk_bg = "#eab308"
                else:
                    risk_label = "LOW RISK"
                    risk_bg = "#22c55e"
                    
                risk_badge = f"<span style='background-color:{risk_bg}; color:white; padding:0.25rem 0.6rem; border-radius:6px; font-size:0.75rem; font-weight:800; vertical-align:middle; text-transform:uppercase;'>{risk_label}</span>"
                
                st.markdown(clean_html(f"""
                    <div class='dispatch-ticket'>
                        <div class='ticket-header'>
                            <span class='ticket-title'>🚨 BTP DISPATCH TICKET</span>
                            <div style='display:flex; align-items:center; gap:8px;'>
                                {risk_badge}
                                <span style='color:#ef4444; font-weight:800;'>RANK #{int(target['priority_rank'])}</span>
                            </div>
                        </div>
                        <div class='ticket-meta'>
                            CASE_ID: BTP-2026-H{int(target['priority_rank']):03d}<br>
                            GENERATION: SYSTEM DYNAMIC GENERATION<br>
                            PRIORITY_LEVEL: {risk_label} ({target['priority_score']:.3f})
                        </div>
                        <div class='tactical-field'>
                            <span class='tactical-label'>Zone Classification</span>
                            <span class='tactical-value' style='color:#2563eb;'>🏷️ {target['semantic_category']}</span>
                        </div>
                        <div class='tactical-field'>
                            <span class='tactical-label'>Nearest BTP Junction</span>
                            <span class='tactical-value'>{target['nearest_btp_junction']}</span>
                            <span style='font-size: 0.85rem; color: #f59e0b; display: block;'>({int(target['junction_distance_meters'])}m from center)</span>
                        </div>
                        <div class='tactical-field'>
                            <span class='tactical-label'>Police Division Station</span>
                            <span class='tactical-value'>{target['top_police_station']}</span>
                        </div>
                        <div class='tactical-field'>
                            <span class='tactical-label'>Volume / CBI Score</span>
                            <span class='tactical-value'>{int(target['total_violations'])} violations / {target['total_blockage_contribution']:.1f}</span>
                        </div>
                        <div class='recommendation-alert'>
                            <div style='font-weight: 800; color: #991b1b; font-size: 0.9rem; margin-bottom: 0.4rem; text-transform: uppercase;'>BTP Patrol Orders:</div>
                            <div class='rec-item'>• <b>Target Vehicle:</b> Tow/Clamp {target['top_vehicle_type'].upper()} units.</div>
                            <div class='rec-item'>• <b>Focus Area:</b> {clean_viol}.</div>
                            <div class='rec-item'>• <b>Active Weekdays:</b> {target['peak_days']}.</div>
                            <div class='rec-item'>• <b>Peak Patrol Hour:</b> {target['peak_hours_window']}.</div>
                        </div>
                        <div class='ticket-barcode'>
                            |||||  |||  ||||  |||||  BTP-DG-H{int(target['priority_rank']):02d}
                        </div>
                    </div>
                """), unsafe_allow_html=True)
                
                # Active patrol status simulation button
                st.markdown("<br>", unsafe_allow_html=True)
                dispatch_key = f"dispatch_{selected_rank}"
                if dispatch_key not in st.session_state:
                    st.session_state[dispatch_key] = False
                    
                if st.session_state[dispatch_key]:
                    st.markdown(clean_html(f"""
                        <div style='background:#eff6ff; border:1px solid #bfdbfe; border-left:4px solid #2563eb; padding:1.1rem; border-radius:12px; margin-bottom:0.5rem;'>
                            <div style='font-weight:700; color:#1e3a8a; font-size:0.85rem; text-transform:uppercase; margin-bottom:0.4rem;'>⚡ ACTIVE DISPATCH STATUS:</div>
                            <div style='font-size:0.9rem; color:#1e40af; line-height:1.4;'>
                                • <b>Patrol Status:</b> <span style='background:#dbeafe; color:#1e40af; padding:0.1rem 0.4rem; border-radius:4px; font-weight:800; font-size:0.75rem;'>DISPATCHED</span><br>
                                • <b>Assigned Team:</b> BTP Towing & Clamping units<br>
                                • <b>Enforcement Action:</b> Clearing {clean_viol} at {target['nearest_btp_junction']}<br>
                                • <b>Estimated ETA:</b> 8 minutes
                            </div>
                        </div>
                    """), unsafe_allow_html=True)
                    if st.button("Cancel Dispatch", key=f"cancel_{selected_rank}"):
                        st.session_state[dispatch_key] = False
                        st.rerun()
                else:
                    if st.button("⚡ ACTIVATE PATROL DISPATCH", key=f"btn_{selected_rank}"):
                        st.session_state[dispatch_key] = True
                        st.toast(f"🚨 Dispatch order sent to BTP {target['top_police_station']} station!")
                        st.rerun()
                        
                # 24-Hour Temporal Risk Profile
                st.markdown("<h5 style='color:#0f172a; margin-top:1.5rem; font-weight:700;'>24-Hour Temporal Risk Profile</h5>", unsafe_allow_html=True)
                hours, profile = get_temporal_risk_profile(target['semantic_category'])
                risk_df = pd.DataFrame({
                    'Hour of Day': [f"{h:02d}:00" for h in hours],
                    'Congestion Risk': profile
                })
                
                fig_risk = px.area(risk_df, x='Hour of Day', y='Congestion Risk', template='plotly_white')
                fig_risk.update_traces(line_color='#ef4444', fillcolor='rgba(239, 68, 68, 0.15)', line_width=2.5)
                fig_risk.update_layout(
                    height=130, margin=dict(l=0, r=0, t=10, b=0),
                    xaxis=dict(title='', showgrid=False, tickmode='array', tickvals=[f"{h:02d}:00" for h in [0, 4, 8, 12, 16, 20, 23]]),
                    yaxis=dict(title='Risk Level', range=[0, 1.05], showgrid=True),
                    plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)'
                )
                st.plotly_chart(fig_risk, use_container_width=True, config={'displayModeBar': False})

    # MODULE 2: TRAFFIC INTELLIGENCE & ANALYTICS
    elif app_mode == "📊 Traffic Intelligence & Analytics":
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(clean_html(f"""
                <div class='kpi-card'>
                    <div class='kpi-icon-container kpi-icon-hotspots'>
                        <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle></svg>
                    </div>
                    <div>
                        <div class='kpi-value'>{len(filtered_hotspots)}</div>
                        <div class='kpi-label'>Hotspot Clusters</div>
                    </div>
                </div>
            """), unsafe_allow_html=True)
        with c2:
            st.markdown(clean_html(f"""
                <div class='kpi-card'>
                    <div class='kpi-icon-container kpi-icon-violations'>
                        <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>
                    </div>
                    <div>
                        <div class='kpi-value'>{len(filtered_df):,}</div>
                        <div class='kpi-label'>Total Violations</div>
                    </div>
                </div>
            """), unsafe_allow_html=True)
        with c3:
            top_station = filtered_df['police_station'].value_counts().index[0] if not filtered_df.empty else "N/A"
            st.markdown(clean_html(f"""
                <div class='kpi-card'>
                    <div class='kpi-icon-container kpi-icon-division'>
                        <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>
                    </div>
                    <div style='overflow: hidden;'>
                        <div class='kpi-value' style='font-size: 1.35rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;'>{top_station}</div>
                        <div class='kpi-label'>Top Division Area</div>
                    </div>
                </div>
            """), unsafe_allow_html=True)
        with c4:
            avg_score = filtered_hotspots['priority_score'].mean() if not filtered_hotspots.empty else 0.0
            st.markdown(clean_html(f"""
                <div class='kpi-card'>
                    <div class='kpi-icon-container kpi-icon-score'>
                        <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><circle cx="12" cy="12" r="6"></circle><circle cx="12" cy="12" r="2"></circle></svg>
                    </div>
                    <div>
                        <div class='kpi-value'>{avg_score:.3f}</div>
                        <div class='kpi-label'>Avg Priority Score</div>
                    </div>
                </div>
            """), unsafe_allow_html=True)
            
        st.markdown("<br><hr style='border-color:#e2e8f0;'><h4 class='section-title'>Strategic Division Analytics & Leaderboard</h4>", unsafe_allow_html=True)
        
        col_l1, col_l2 = st.columns([3, 2])
        with col_l1:
            st.markdown("<h5 style='color:#0f172a; font-weight:700;'>BTP Division Leaderboard (Congestion Comparison)</h5>", unsafe_allow_html=True)
            if not df.empty:
                station_cbi = df.groupby('police_station')['blockage_contribution'].sum().reset_index()
                station_cbi = station_cbi.sort_values('blockage_contribution', ascending=False).head(10)
                fig_lead = px.bar(
                    station_cbi, x='blockage_contribution', y='police_station', orientation='h',
                    color='blockage_contribution', color_continuous_scale='Reds',
                    labels={'blockage_contribution': 'Total Division Blockage (CBI)', 'police_station': 'BTP Division Station'},
                    template='plotly_white'
                )
                fig_lead.update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0), coloraxis_showscale=False)
                st.plotly_chart(fig_lead, use_container_width=True)
        with col_l2:
            st.markdown("<h5 style='color:#0f172a; font-weight:700;'>Violation Month-over-Month Trend</h5>", unsafe_allow_html=True)
            if not filtered_df.empty:
                month_order = ['Nov', 'Dec', 'Jan', 'Feb', 'Mar', 'Apr', 'May']
                monthly_df = filtered_df.groupby('month_name')['id'].count().reset_index()
                monthly_df.columns = ['month_name', 'violation_count']
                monthly_df['month_cat'] = pd.Categorical(monthly_df['month_name'], categories=month_order, ordered=True)
                monthly_df = monthly_df.sort_values('month_cat')
                fig = px.line(monthly_df, x='month_name', y='violation_count', markers=True, template='plotly_white')
                fig.update_traces(line_color='#2563eb', line_width=3, marker=dict(size=8))
                fig.update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig, use_container_width=True)
                
        st.markdown("<br>", unsafe_allow_html=True)
        col_b1, col_b2 = st.columns(2)
        with col_b1:
            st.markdown("<h5 style='color:#0f172a; font-weight:700;'>Top 10 Blocked Junctions (CBI)</h5>", unsafe_allow_html=True)
            df_junc = filtered_df[(filtered_df['nearest_junction_name'].notna()) & (filtered_df['nearest_junction_name'] != 'No Junction')]
            if not df_junc.empty:
                junc_cbi = df_junc.groupby('nearest_junction_name')['blockage_contribution'].sum().reset_index()
                junc_cbi = junc_cbi.sort_values('blockage_contribution', ascending=False).head(10)
                fig_j = px.bar(
                    junc_cbi, x='blockage_contribution', y='nearest_junction_name', orientation='h',
                    color='blockage_contribution', color_continuous_scale='Blues',
                    labels={'blockage_contribution': 'Blockage Index (CBI)', 'nearest_junction_name': 'Junction'},
                    template='plotly_white'
                )
                fig_j.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0), showlegend=False)
                st.plotly_chart(fig_j, use_container_width=True)
        with col_b2:
            st.markdown("<h5 style='color:#0f172a; font-weight:700;'>Vehicle Risk Classification Split</h5>", unsafe_allow_html=True)
            if not filtered_df.empty:
                veh_counts = filtered_df['vehicle_type'].value_counts().reset_index()
                veh_counts.columns = ['vehicle_type', 'count']
                fig_v = px.pie(veh_counts.head(7), values='count', names='vehicle_type', color_discrete_sequence=px.colors.sequential.Blues_r, template='plotly_white')
                fig_v.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig_v, use_container_width=True)

        st.markdown("<br>", unsafe_allow_html=True)
        col_c1, col_c2 = st.columns([3, 2])
        with col_c1:
            st.markdown("<h5 style='color:#0f172a; font-weight:700;'>🚨 BTP Chronic Offender Watchlist</h5>", unsafe_allow_html=True)
            if not filtered_df.empty:
                offender_group = filtered_df.groupby(['vehicle_number', 'vehicle_type', 'police_station']).agg(
                    offenses=('id', 'count'), total_cbi=('blockage_contribution', 'sum')
                ).reset_index()
                offender_group = offender_group.sort_values('total_cbi', ascending=False).head(10)
                offender_group.columns = ['Vehicle Reg No', 'Vehicle Class', 'Primary Division', 'Offenses Count', 'Cumulative CBI Blockage']
                st.dataframe(offender_group, use_container_width=True, height=220)
        with col_c2:
            st.markdown("<h5 style='color:#0f172a; font-weight:700;'>Repeat Offense Distribution</h5>", unsafe_allow_html=True)
            if not filtered_df.empty:
                repeat_df = filtered_df['is_repeat_offender'].value_counts().reset_index()
                repeat_df.columns = ['Is Repeat Offender', 'Count']
                repeat_df['Is Repeat Offender'] = repeat_df['Is Repeat Offender'].map({True: 'Repeat Offender (>1)', False: 'Single Violation'})
                fig_r = px.pie(repeat_df, values='Count', names='Is Repeat Offender', color_discrete_sequence=['#cbd5e1', '#2563eb'], template='plotly_white')
                fig_r.update_layout(height=220, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig_r, use_container_width=True)
                
        st.markdown("<br><h5 style='color:#0f172a; font-weight:700;'>📋 Complete Hotspot Priority Database</h5>", unsafe_allow_html=True)
        display_cols = ['priority_rank', 'priority_score', 'semantic_category', 'nearest_btp_junction', 'junction_distance_meters', 'total_violations', 'top_police_station', 'top_vehicle_type']
        styled_df = filtered_hotspots[display_cols].copy()
        styled_df.columns = ['Rank', 'Score', 'Category', 'Nearest Junction', 'Distance (m)', 'Violations', 'Station', 'Top Vehicle']
        st.dataframe(styled_df, use_container_width=True, height=240)
        
        st.markdown(clean_html("""
            <div style='background:#fef3c7; border:1px solid #fde68a; border-left:4px solid #d97706; padding:1.1rem; border-radius:12px; margin-top:1.5rem;'>
                <div style='font-weight:700; color:#92400e; font-size:0.9rem; text-transform:uppercase; margin-bottom:0.4rem;'>⚠️ CRITICAL HACKATHON INSIGHT: THE UPLOAD HOUR BIAS LANDMINE</div>
                <div style='font-size:0.88rem; color:#b45309; line-height:1.4;'>
                    <b>Brutal Truth</b>: Standard time-series models (like Prophet or LSTMs) trained on this raw dataset will predict that parking violations peak heavily at <b>4 AM</b>, leading to recommendations of deploying patrol officers in empty business hubs at night. 
                    This is a false pattern caused by <b>shift-end batch uploads</b> (officers syncing all challans at the end of their shifts). 
                    Our solution explicitly handles this bias by ignoring raw timestamps in the scheduling logic and using <b>semantic zone category peak windows</b> (e.g. morning/evening peaks for metro stations, afternoon/evening peaks for commercial areas) to schedule realistic, actionable police patrols.
                </div>
            </div>
        """), unsafe_allow_html=True)

    # MODULE 3: POLICY & RESOURCE OPTIMIZER
    elif app_mode == "🤖 Policy & Resource Optimizer":
        st.markdown("<h4 class='section-title'>Tactical Policy Sandbox & Resource Optimizer</h4>", unsafe_allow_html=True)
        st.markdown(
            "This simulator models BTP macro-level operations. You can toggle city-wide policing policies in the sidebar "
            "and allocate towing/clamping fleets below to observe simulated impacts on the overall carriageway blockage footprint."
        )
        
        col_sim1, col_sim2 = st.columns(2)
        with col_sim1:
            total_tow_trucks = st.slider("Total Available Towing Trucks", 1, 30, 10, help="Total tow trucks available city-wide for BTP deployment.")
        with col_sim2:
            total_clamp_teams = st.slider("Total Available Clamping Teams", 2, 50, 20, help="Total clamping teams available city-wide for BTP deployment.")
            
        if not filtered_hotspots.empty:
            alloc_df = filtered_hotspots.copy()
            alloc_df['allocation_weight'] = alloc_df['priority_score'] * alloc_df['total_violations']
            sum_weight = alloc_df['allocation_weight'].sum()
            
            if sum_weight > 0:
                alloc_df['allocated_tow'] = (alloc_df['allocation_weight'] / sum_weight * total_tow_trucks).round().astype(int)
                alloc_df['allocated_clamp'] = (alloc_df['allocation_weight'] / sum_weight * total_clamp_teams).round().astype(int)
            else:
                alloc_df['allocated_tow'] = 0
                alloc_df['allocated_clamp'] = 0
                
            def adjust_alloc(df_col, total_limit):
                diff = total_limit - df_col.sum()
                if diff > 0:
                    for idx in range(min(diff, len(df_col))):
                        df_col.iloc[idx] += 1
                elif diff < 0:
                    for idx in range(len(df_col)-1, -1, -1):
                        if df_col.iloc[idx] > 0:
                            df_col.iloc[idx] -= 1
                            diff += 1
                            if diff == 0:
                                break
                                
            adjust_alloc(alloc_df['allocated_tow'], total_tow_trucks)
            adjust_alloc(alloc_df['allocated_clamp'], total_clamp_teams)
            
            allocated_spots = alloc_df[(alloc_df['allocated_tow'] > 0) | (alloc_df['allocated_clamp'] > 0)]
            coverage_pct = (len(allocated_spots) / len(alloc_df)) * 100
            
            relief_indices = []
            for _, r in alloc_df.iterrows():
                spot_cbi = r['total_blockage_contribution']
                t = r['allocated_tow']
                c = r['allocated_clamp']
                eff_reduction = min(0.90, (1 - np.exp(-0.35 * t - 0.15 * c)))
                relief_indices.append(spot_cbi * eff_reduction)
                
            total_relief_cbi = sum(relief_indices)
            initial_cbi = alloc_df['total_blockage_contribution'].sum()
            relief_pct = (total_relief_cbi / initial_cbi) * 100 if initial_cbi > 0 else 0
            remaining_cbi = initial_cbi - total_relief_cbi
            
            st.markdown(clean_html(f"""
                <div style='background:#f0fdf4; border:1px solid #dcfce7; border-left:4px solid #16a34a; padding:1.1rem; border-radius:12px; margin-bottom:1.5rem;'>
                    <div style='font-weight:700; color:#14532d; font-size:0.9rem; text-transform:uppercase; margin-bottom:0.4rem;'>🔮 SIMULATION FORECAST RESULTS:</div>
                    <div style='font-size:0.9rem; color:#166534; line-height:1.4;'>
                        • <b>Active Hotspots Covered:</b> {len(allocated_spots)} out of {len(alloc_df)} ({coverage_pct:.1f}%)<br>
                        • <b>Overall Congestion Reduction:</b> <span style='color:#16a34a; font-weight:800;'>{relief_pct:.1f}% relief</span> city-wide<br>
                        • <b>Cumulative Congestion Index (CBI):</b> Reduced from {initial_cbi:.1f} to {remaining_cbi:.1f}
                    </div>
                </div>
            """), unsafe_allow_html=True)
            
            sim_df = pd.DataFrame({
                'Scenario': ['Initial Blockage (Before)', 'Optimized Allocations (After)'],
                'Blockage Index': [initial_cbi, remaining_cbi]
            })
            fig_p = px.bar(
                sim_df, x='Blockage Index', y='Scenario', orientation='h', color='Scenario',
                color_discrete_map={'Initial Blockage (Before)': '#ef4444', 'Optimized Allocations (After)': '#22c55e'},
                template='plotly_white'
            )
            fig_p.update_layout(height=140, margin=dict(l=0, r=0, t=10, b=0), showlegend=False)
            st.plotly_chart(fig_p, use_container_width=True, config={'displayModeBar': False})
            
            st.markdown("<br><h5 style='color:#0f172a; font-weight:700;'>📋 Dynamic Resource Allocation Table</h5>", unsafe_allow_html=True)
            show_alloc_df = alloc_df[(alloc_df['allocated_tow'] > 0) | (alloc_df['allocated_clamp'] > 0)][
                ['priority_rank', 'nearest_btp_junction', 'total_violations', 'priority_score', 'allocated_tow', 'allocated_clamp']
            ]
            show_alloc_df.columns = ['Rank', 'Target Junction', 'Violations', 'Priority Score', 'Tow Trucks Allocated', 'Clamping Squads Allocated']
            st.dataframe(show_alloc_df, use_container_width=True, height=260)
        else:
            st.info("No hotspots available for simulation.")

    # MODULE 4: MAPMYINDIA API PLAYGROUND
    elif app_mode == "🗺️ MapmyIndia API Playground":
        st.markdown("<h4 class='section-title'>MapmyIndia (Mappls) API Integration Playground</h4>", unsafe_allow_html=True)
        st.markdown(
            "This sandbox enables direct querying of MapmyIndia's REST API servers. Choose a hotspot "
            "to test live reverse geocoding and driving routing from the top police division stations."
        )
        
        if not mappls_key:
            st.info("🔑 Please enter a valid MapmyIndia API Key in the sidebar to unlock live query capabilities.")
        elif MapplsClient is None:
            st.error("Error: MapmyIndia Client module (`mappls_client.py`) not found in workspace.")
        else:
            client = MapplsClient(mappls_key)
            
            test_rank = st.selectbox("Select Hotspot to Query", hotspots['priority_rank'].values)
            test_target = hotspots[hotspots['priority_rank'] == test_rank].iloc[0]
            lat, lon = test_target['center_lat'], test_target['center_lon']
            
            c_test_l, c_test_r = st.columns(2)
            with c_test_l:
                st.markdown("<h5 style='font-weight:700;'>1. Reverse Geocoding (Coordinates to Address)</h5>", unsafe_allow_html=True)
                st.write(f"Query Coordinates: `{lat:.6f}, {lon:.6f}`")
                if st.button("Query Mappls Geocode API", key="btn_geocode"):
                    with st.spinner("Calling MapmyIndia servers..."):
                        res = client.reverse_geocode(lat, lon)
                        if res.get("status") == "success":
                            st.success("Successfully resolved address!")
                            st.write(f"**Resolved Address:** {res['formatted_address']}")
                            st.json(res['raw'])
                        else:
                            st.error(f"Geocoding failed: {res.get('message')}")
                            if 'detail' in res:
                                st.code(res['detail'])
                                
            with c_test_r:
                st.markdown("<h5 style='font-weight:700;'>2. Tactical Dispatch Routing (From Police Station)</h5>", unsafe_allow_html=True)
                station_name = test_target['top_police_station']
                station_df = df[df['police_station'] == station_name]
                if not station_df.empty:
                    s_lat, s_lon = station_df['latitude'].mean(), station_df['longitude'].mean()
                else:
                    s_lat, s_lon = 12.97, 77.59
                    
                st.write(f"Source Division: **{station_name} Station** (`{s_lat:.6f}, {s_lon:.6f}`)")
                st.write(f"Destination: **Hotspot #{int(test_target['priority_rank'])}** (`{lat:.6f}, {lon:.6f}`)")
                
                if st.button("Query Mappls Routing API", key="btn_routing"):
                    with st.spinner("Calculating optimal route..."):
                        res = client.get_route_details(s_lat, s_lon, lat, lon)
                        if res.get("status") == "success":
                            st.success("Successfully fetched route!")
                            st.write(f"• **Driving Distance:** {res['distance_km']} km")
                            st.write(f"• **Estimated Duration:** {res['duration_mins']} minutes")
                            st.code(f"Route Geometry (Polyline): {res['geometry'][:100]}...")
                        else:
                            st.error(f"Routing failed: {res.get('message')}")
                            if 'detail' in res:
                                st.code(res['detail'])

