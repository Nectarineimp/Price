import json
import urllib.request
import pandas as pd
from datetime import datetime

def fetch_deribit_btc_options():
    """
    Fetches live BTC options chain data from Deribit REST API v2
    without requiring API credentials.
    """
    print("Fetching active BTC instruments from Deribit...")
    url = "https://www.deribit.com/api/v2/public/get_instruments?currency=BTC&kind=option&expired=false"
    
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req) as response:
        raw_data = json.loads(response.read().decode())
    
    instruments = raw_data['result']
    print(f"Retrieved {len(instruments)} active option contracts.")

    records = []
    print("Fetching orderbook/ticker data for each instrument...")
    
    for i, inst in enumerate(instruments):
        name = inst['instrument_name']
        strike = inst['strike']
        option_type = inst['option_type'] # 'call' or 'put'
        expiration_ms = inst['expiration_timestamp']
        
        # Convert timestamp to human readable date
        exp_date = datetime.utcfromtimestamp(expiration_ms / 1000.0)
        
        # Fetch current mark price and mark IV for each instrument
        ticker_url = f"https://www.deribit.com/api/v2/public/ticker?instrument_name={name}"
        t_req = urllib.request.Request(ticker_url, headers={'User-Agent': 'Mozilla/5.0'})
        
        try:
            with urllib.request.urlopen(t_req) as t_resp:
                t_data = json.loads(t_resp.read().decode())['result']
                
                records.append({
                    'instrument': name,
                    'expiration_date': exp_date.strftime('%Y-%m-%d'),
                    'days_to_expiration': (exp_date - datetime.utcnow()).days,
                    'strike': strike,
                    'option_type': option_type,
                    'underlying_price': t_data.get('underlying_price'),
                    'mark_price_in_btc': t_data.get('mark_price'),
                    'mark_price_usd': t_data.get('mark_price', 0) * t_data.get('underlying_price', 0),
                    'bid_price': t_data.get('best_bid_price'),
                    'ask_price': t_data.get('best_ask_price'),
                    'mark_iv': t_data.get('mark_iv'), # Volatility in %
                    'open_interest': t_data.get('open_interest')
                })
        except Exception as e:
            print(f"Skipping {name} due to fetch error: {e}")
            
        if (i + 1) % 50 == 0 or (i + 1) == len(instruments):
            print(f"Processed {i + 1}/{len(instruments)} options...")

    df = pd.DataFrame(records)
    
    # Quick sanity check/clean
    df = df.dropna(subset=['mark_iv'])
    df = df[df['mark_iv'] > 0] # Filter out dead/unpriced instruments
    
    filename = "btc_options_chain.csv"
    df.to_csv(filename, index=False)
    print(f"\nSuccessfully downloaded {len(df)} live records to '{filename}'!")
    return df

if __name__ == "__main__":
    df = fetch_deribit_btc_options()
    print("\nSample Data (First 5 records):")
    print(df[['instrument', 'expiration_date', 'strike', 'option_type', 'mark_iv', 'open_interest']].head())