import pandas as pd
import numpy as np
import ast
import os
import argparse
from sklearn.neighbors import BallTree

# Bounding box for Bengaluru
LAT_MIN, LAT_MAX = 12.80, 13.30
LON_MIN, LON_MAX = 77.40, 77.80

def clean_data(input_path):
    print(f"Reading dataset from {input_path}...")
    df = pd.read_csv(input_path)
    print(f"Initial shape: {df.shape}")

    # 1. Drop 100% NULL columns
    cols_to_drop = ['description', 'action_taken_timestamp', 'closed_datetime', 'data_sent_to_scita_timestamp']
    df = df.drop(columns=[c for c in cols_to_drop if c in df.columns], errors='ignore')

    # 2. Filter out invalid/rejected/duplicate challans
    if 'validation_status' in df.columns:
        invalid_statuses = ['rejected', 'duplicate', 'processing']
        df = df[~df['validation_status'].isin(invalid_statuses)]
        print(f"Shape after filtering validation status: {df.shape}")

    # 3. Filter coordinates outside Bengaluru
    df = df[df['latitude'].between(LAT_MIN, LAT_MAX) & df['longitude'].between(LON_MIN, LON_MAX)]
    print(f"Shape after GPS bounding box filter: {df.shape}")

    # 4. Parse violation_type JSON-like lists
    def parse_violations(val):
        if pd.isna(val):
            return []
        try:
            return ast.literal_eval(val)
        except:
            return []

    df['viol_list'] = df['violation_type'].apply(parse_violations)
    
    # Fill missing fields
    if 'location' in df.columns:
        df = df.dropna(subset=['location'])

    # 5. Extract month, weekday, and check hour distribution (avoid raw hour in models)
    df['created_dt'] = pd.to_datetime(df['created_datetime'], errors='coerce')
    df['month'] = df['created_dt'].dt.month
    df['month_name'] = df['created_dt'].dt.strftime('%b')
    df['weekday'] = df['created_dt'].dt.day_name()
    df['hour'] = df['created_dt'].dt.hour # Keep for verification of bias, not for models

    return df

def map_nearest_junctions(df):
    print("Mapping 'No Junction' records to nearest known BTP junctions...")
    
    # Extract known junction locations (excluding 'No Junction')
    known_junc = df[
        (df['junction_name'].notna()) & 
        (df['junction_name'] != 'No Junction') & 
        (df['junction_name'].str.strip() != '')
    ].copy()
    
    if known_junc.empty:
        print("Warning: No named junctions found in the dataset to map to!")
        df['nearest_junction_name'] = df['junction_name']
        df['junction_distance_meters'] = 0.0
        return df

    # Find the average GPS coordinate for each unique junction name to get single node centers
    junc_centers = known_junc.groupby('junction_name')[['latitude', 'longitude']].mean().reset_index()
    print(f"Found {len(junc_centers)} unique BTP junctions with coordinates.")

    # Convert coordinates to radians for BallTree haversine distance
    junc_coords_rad = np.radians(junc_centers[['latitude', 'longitude']].values)
    
    # Fit a BallTree on junction centers
    tree = BallTree(junc_coords_rad, metric='haversine')
    
    # Query coordinates for all rows in the dataset
    all_coords_rad = np.radians(df[['latitude', 'longitude']].values)
    distances_rad, indices = tree.query(all_coords_rad, k=1)
    
    # Earth's radius in meters
    R_EARTH_METERS = 6371000.0
    df['nearest_junction_name'] = junc_centers.iloc[indices.flatten()]['junction_name'].values
    df['junction_distance_meters'] = distances_rad.flatten() * R_EARTH_METERS

    # For rows that already have a specific named junction, override nearest with their own name and 0m distance
    has_junc_mask = (df['junction_name'].notna()) & (df['junction_name'] != 'No Junction') & (df['junction_name'].str.strip() != '')
    df.loc[has_junc_mask, 'nearest_junction_name'] = df.loc[has_junc_mask, 'junction_name']
    df.loc[has_junc_mask, 'junction_distance_meters'] = 0.0

    print("Nearest junction mapping completed successfully.")
    return df

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default=r"C:\Users\deepi\Downloads\jan to may police violation_anonymized791b166.csv")
    parser.add_argument('--output', default=r"D:\gridlock_parkguard\data_clean.csv")
    args = parser.parse_args()

    # Create directories if they do not exist
    os.makedirs(os.path.dirname(args.output), exist_ok=True)

    df = clean_data(args.input)
    df = map_nearest_junctions(df)
    
    print(f"Saving cleaned dataset to {args.output}...")
    df.to_csv(args.output, index=False)
    print("Done!")

if __name__ == "__main__":
    main()
