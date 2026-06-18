import pandas as pd
import numpy as np
import ast
import os
import argparse
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import MinMaxScaler

SEVERITY_WEIGHTS = {
    "WRONG PARKING":                                   1.0,
    "NO PARKING":                                      1.2,
    "PARKING IN A MAIN ROAD":                          1.5,
    "PARKING ON FOOTPATH":                             2.0,
    "DOUBLE PARKING":                                  2.0,
    "PARKING NEAR BUSTOP/SCHOOL/HOSPITAL ETC":         2.5,
    "PARKING NEAR ROAD CROSSING":                      2.5,
    "PARKING NEAR TRAFFIC LIGHT OR ZEBRA CROSS":       2.5,
    "PARKING OPPOSITE TO ANOTHER PARKED VEHICLE":      2.0,
    "PARKING OTHER THAN BUS STOP":                     1.5,
}
DEFAULT_WEIGHT = 1.0

VEHICLE_RISK = {
    'HGV':                   5,
    'LORRY/GOODS VEHICLE':   5,
    'PRIVATE BUS':           4,
    'BUS (BMTC/KSRTC)':      4,
    'LGV':                   3,
    'MAXI-CAB':              3,
    'TEMPO':                 2,
    'VAN':                   2,
    'GOODS AUTO':            2,
    'CAR':                   1,
    'PASSENGER AUTO':        1,
    'MOTOR CYCLE':           1,
    'SCOOTER':               1,
    'MOPED':                 1,
}
DEFAULT_RISK = 1

def compute_risk_features(df):
    print("Computing violation severity scores and vehicle risk classes...")
    
    # Ensure viol_list is treated as actual lists
    if 'viol_list' in df.columns:
        # Convert string representations of list back to list if needed
        if isinstance(df['viol_list'].iloc[0], str):
            df['viol_list'] = df['viol_list'].apply(lambda x: ast.literal_eval(x) if x.startswith('[') else [])
    else:
        df['viol_list'] = [[]] * len(df)

    # Calculate severity score
    df['severity_score'] = df['viol_list'].apply(
        lambda lst: sum(SEVERITY_WEIGHTS.get(v, DEFAULT_WEIGHT) for v in lst) if isinstance(lst, list) else DEFAULT_WEIGHT
    )

    # Calculate vehicle risk
    df['vehicle_risk'] = df['vehicle_type'].map(VEHICLE_RISK).fillna(DEFAULT_RISK).astype(int)

    # Calculate Carriageway Blockage Contribution
    df['blockage_contribution'] = df['severity_score'] * df['vehicle_risk']

    # Calculate Repeat Offender status
    print("Identifying repeat offender vehicles...")
    if 'vehicle_number' in df.columns:
        repeat_count = df.groupby('vehicle_number')['id'].transform('count')
        df['repeat_offense_count'] = repeat_count
        df['is_repeat_offender'] = repeat_count > 1
    else:
        df['is_repeat_offender'] = False
        df['repeat_offense_count'] = 1

    return df

def run_dbscan_clustering(df, search_radius_meters=300, min_samples=50):
    print(f"Running DBSCAN clustering (radius = {search_radius_meters}m, min_violations = {min_samples})...")
    
    # Earth's radius in meters
    R_EARTH = 6371000.0
    
    # Convert search radius to radians for haversine
    eps_rad = search_radius_meters / R_EARTH
    
    # Get radian coordinates
    coords_rad = np.radians(df[['latitude', 'longitude']].values)
    
    # Fit DBSCAN
    db = DBSCAN(eps=eps_rad, min_samples=min_samples, metric='haversine', n_jobs=-1).fit(coords_rad)
    
    df['cluster_id'] = db.labels_
    n_clusters = len(set(db.labels_)) - (1 if -1 in db.labels_ else 0)
    n_noise = (db.labels_ == -1).sum()
    print(f"DBSCAN finished. Identified {n_clusters} clusters. {n_noise} rows classified as scattered noise.")
    return df

def get_top_weekdays(series):
    counts = series.value_counts()
    if len(counts) >= 2:
        return f"{counts.index[0]} & {counts.index[1]}"
    elif len(counts) == 1:
        return f"{counts.index[0]}"
    else:
        return "All Weekdays"

def get_peak_hours(series):
    if series.empty:
        return "9-11 AM & 5-8 PM"
    counts = series.value_counts()
    if counts.empty:
        return "9-11 AM & 5-8 PM"
    peak_hour = counts.idxmax()
    start_hour = (peak_hour - 1) % 24
    end_hour = (peak_hour + 2) % 24
    
    def format_hour(h):
        if h == 0:
            return "12 AM"
        elif h == 12:
            return "12 PM"
        elif h > 12:
            return f"{h-12} PM"
        else:
            return f"{h} AM"
            
    return f"{format_hour(start_hour)} - {format_hour(end_hour)}"

def build_hotspots_profiles(df):
    print("Building detailed profiles and ranking hotspots...")
    
    # Group by cluster ID, excluding noise (-1)
    df_clustered = df[df['cluster_id'] >= 0]
    
    if df_clustered.empty:
        print("Warning: No clusters found!")
        return pd.DataFrame()

    # Base profile aggregation
    hotspots = df_clustered.groupby('cluster_id').agg(
        center_lat=('latitude', 'mean'),
        center_lon=('longitude', 'mean'),
        total_violations=('id', 'count'),
        avg_severity=('severity_score', 'mean'),
        total_severity=('severity_score', 'sum'),
        avg_vehicle_risk=('vehicle_risk', 'mean'),
        total_blockage_contribution=('blockage_contribution', 'sum'),
        unique_vehicles=('vehicle_number', 'nunique'),
        repeat_offender_violations=('is_repeat_offender', 'sum'),
        nearest_btp_junction=('nearest_junction_name', lambda x: x.value_counts().idxmax()),
        junction_distance_meters=('junction_distance_meters', 'mean'),
        top_police_station=('police_station', lambda x: x.value_counts().idxmax()),
        top_vehicle_type=('vehicle_type', lambda x: x.value_counts().idxmax()),
        top_violation=('violation_type', lambda x: x.value_counts().idxmax()),
        peak_days=('weekday', get_top_weekdays),
        peak_hours_window=('hour', get_peak_hours)
    ).reset_index()

    # Calculate Priority Score (normalized weighted index)
    # We want hotspots with:
    # 1. High volume of violations (40%)
    # 2. High severity and blockage contribution (35%)
    # 3. High proximity to junctions (25% - closer to junction = higher congestion risk)
    scaler = MinMaxScaler()
    
    # Invert junction distance so that smaller distance (closer to junction) gets higher score
    max_dist = hotspots['junction_distance_meters'].max()
    hotspots['junc_proximity'] = max_dist - hotspots['junction_distance_meters']

    norm_cols = ['total_violations', 'total_blockage_contribution', 'junc_proximity']
    norm_data = scaler.fit_transform(hotspots[norm_cols])
    
    hotspots['priority_score'] = (
        0.40 * norm_data[:, 0] +  # Volume
        0.35 * norm_data[:, 1] +  # Congestion Blockage
        0.25 * norm_data[:, 2]    # Junction Proximity
    )

    # Apply semantic category tagging
    def get_semantic_category(row):
        text = f"{row['nearest_btp_junction']} {row['top_violation']} {row['top_police_station']}".lower()
        if 'metro' in text:
            return 'Metro Station Spillover'
        elif any(kw in text for kw in ['mall', 'plaza', 'market', 'commercial', 'shopping', 'bazar', 'bazaar', 'complex', 'arcade']):
            return 'Commercial Hub'
        elif any(kw in text for kw in ['event', 'stadium', 'expo', 'hall', 'ground', 'palace']):
            return 'Event / Venue Spillover'
        elif any(kw in text for kw in ['crossing', 'junction', 'circle', 'cross', 'flyover', 'signal', 'road', 'street']):
            return 'Intersection Gridlock'
        else:
            return 'Transit Corridor'

    hotspots['semantic_category'] = hotspots.apply(get_semantic_category, axis=1)

    # Override peak hours window with smart traffic-engineered patrol schedules (to correct upload logs bias)
    def map_smart_hours(category):
        if category == 'Metro Station Spillover':
            return "8:00 AM - 11:00 AM & 5:00 PM - 8:00 PM"
        elif category == 'Commercial Hub':
            return "11:00 AM - 2:00 PM & 4:00 PM - 9:00 PM"
        elif category == 'Event / Venue Spillover':
            return "3:00 PM - 10:00 PM"
        elif category == 'Intersection Gridlock':
            return "9:00 AM - 12:00 PM & 5:00 PM - 8:30 PM"
        else: # Transit Corridor
            return "8:30 AM - 11:30 AM & 5:30 PM - 8:30 PM"

    hotspots['peak_hours_window'] = hotspots['semantic_category'].apply(map_smart_hours)

    hotspots = hotspots.sort_values('priority_score', ascending=False).reset_index(drop=True)
    hotspots['priority_rank'] = hotspots.index + 1

    return hotspots

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default=r"D:\gridlock_parkguard\data_clean.csv")
    parser.add_argument('--output-data', default=r"D:\gridlock_parkguard\data_annotated.csv")
    parser.add_argument('--output-hotspots', default=r"D:\gridlock_parkguard\hotspots.csv")
    parser.add_argument('--radius', type=int, default=300, help="DBSCAN search radius in meters")
    parser.add_argument('--min-samples', type=int, default=50, help="Minimum violations to form a hotspot")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    df = compute_risk_features(df)
    # Fast reload if clustering was already executed
    if os.path.exists(args.output_data):
        print(f"Annotated file {args.output_data} exists. Loading pre-computed clusters to save time...")
        annotated_df = pd.read_csv(args.output_data)
        if 'cluster_id' in annotated_df.columns:
            df['cluster_id'] = annotated_df['cluster_id']
            print("Loaded pre-computed clusters successfully.")
        else:
            df = run_dbscan_clustering(df, search_radius_meters=args.radius, min_samples=args.min_samples)
    else:
        df = run_dbscan_clustering(df, search_radius_meters=args.radius, min_samples=args.min_samples)
    
    hotspots = build_hotspots_profiles(df)
    
    print(f"Saving annotated data to {args.output_data}...")
    df.to_csv(args.output_data, index=False)
    
    print(f"Saving hotspots profiles to {args.output_hotspots}...")
    hotspots.to_csv(args.output_hotspots, index=False)
    print("Done!")

if __name__ == "__main__":
    main()
