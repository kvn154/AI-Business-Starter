import os
import pandas as pd
import numpy as np
import re
from datetime import datetime

def clean_product_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # --- Clean scraped_at first ---
    df['scraped_at'] = pd.to_datetime(df['scraped_at'], errors='coerce')

    # --- 1. Clean rating ---
    # "4.6 out of 5 stars" → 4.6
    df['rating'] = (
        df['rating']
        .astype(str)
        .str.extract(r'(\d+(\.\d+)?)')[0]
        .astype(float)
    )

    # --- 2. Clean num_reviews ---
    # "(56.6K)" → 56600
    def parse_num_reviews(val):
        if pd.isna(val):
            return np.nan
        text = str(val)
        match = re.search(r'([\d\.]+)([KkMm]?)', text)
        if not match:
            return np.nan
        num, suffix = match.groups()
        num = float(num)
        if suffix.lower() == 'k':
            num *= 1_000
        elif suffix.lower() == 'm':
            num *= 1_000_000
        return int(num)

    df['num_reviews'] = df['num_reviews'].apply(parse_num_reviews)

    # --- 3. Convert delivery dates ---
    # "Tomorrow, Nov 3" or "Thu, Nov 6"
    def parse_delivery_date(date_str, ref_date):
        if pd.isna(date_str) or pd.isna(ref_date):
            return np.nan
        text = str(date_str).strip()
        try:
            if 'Tomorrow' in text:
                return ref_date + pd.Timedelta(days=1)
            # extract month and day
            match = re.search(r'([A-Za-z]+)\s+(\d{1,2})', text)
            if not match:
                return np.nan
            month_name, day = match.groups()
            year = ref_date.year
            parsed_date = pd.to_datetime(f"{month_name} {int(day)}, {year}")
            if parsed_date < ref_date:
                parsed_date = parsed_date.replace(year=year + 1)
            return parsed_date
        except Exception:
            return np.nan

    df['delivery_fast'] = df.apply(lambda x: parse_delivery_date(x['delivery_fast'], x['scraped_at']), axis=1)
    df['delivery_normal'] = df.apply(lambda x: parse_delivery_date(x['delivery_normal'], x['scraped_at']), axis=1)

    # --- NEW: Calculate delivery days ---
    # Calculate the difference in days between scraped_at and delivery dates
    df['delivery_days_fast'] = (df['delivery_fast'] - df['scraped_at']).dt.days
    df['delivery_days_normal'] = (df['delivery_normal'] - df['scraped_at']).dt.days

    # --- 4. Split num_purchases ---
    # "2K+ bought in past month" → 2000, "past month"
    def parse_num_purchases(val):
        if pd.isna(val):
            return pd.Series({'min_num_purchases': np.nan, 'purchase_period': np.nan})
        text = str(val)
        match = re.search(r'([\d\.]+)([KkMm]?).*bought.*?(past\s+\w+|\w+\s+ago)', text)
        if not match:
            return pd.Series({'min_num_purchases': np.nan, 'purchase_period': np.nan})
        num, suffix, period = match.groups()
        num = float(num)
        if suffix.lower() == 'k':
            num *= 1_000
        elif suffix.lower() == 'm':
            num *= 1_000_000
        return pd.Series({'min_num_purchases': int(num), 'purchase_period': period.strip()})

    df = pd.concat([df, df['num_purchases'].apply(parse_num_purchases)], axis=1)

    # --- 5. Clean was_price ---
    # "$37.99" → 37.99
    df['was_price'] = (
        df['was_price']
        .astype(str)
        .str.replace(r'[^0-9\.]', '', regex=True)
        .replace('', np.nan)
        .astype(float)
    )

    return df


def process_and_clean_file(file_path: str):
    # Ensure output directory exists
    output_dir = "clean_data"
    os.makedirs(output_dir, exist_ok=True)

    # Extract the file name only
    file_name = os.path.basename(file_path)

    # Read the CSV
    try:
        df = pd.read_csv(file_path)
    except Exception as e:
        raise RuntimeError(f"Failed to read {file_path}: {e}")

    # Clean using the previous function
    df_clean = clean_product_dataframe(df)

    # Save cleaned data
    output_path = os.path.join(output_dir, file_name)
    try:
        df_clean.to_csv(output_path, index=False)
    except Exception as e:
        raise RuntimeError(f"Failed to save cleaned file: {e}")

    print(f"cleaned file saved to: {output_path}")
    return output_path