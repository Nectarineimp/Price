import pandas as pd
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.stats import norm

# 1. Load data
df = pd.read_csv("btc_options_chain.csv")

# 2. Filter for target expiry (End of Year 2026)
# Let's see what expiries we have and pick the one closest to Dec 2026
df['expiration_date'] = pd.to_datetime(df['expiration_date'])
late_2026 = df[df['expiration_date'].dt.year == 2026].sort_values('days_to_expiration')

if late_2026.empty:
    # Fallback to longest available expiry if exact year isn't matching perfectly
    target_date = df['expiration_date'].max()
else:
    # Target late December or the furthest out in 2026
    target_date = late_2026['expiration_date'].max()

target_df = df[df['expiration_date'] == target_date].copy()
target_df = target_df[target_df['open_interest'] > 0] # Filter out ghost strikes

print(f"Analyzing options for expiry: {target_date.strftime('%Y-%m-%d')}")
print(f"Days to expiration (T): {target_df['days_to_expiration'].iloc[0]}")

# 3. Setup Black-Scholes helper to map IV back to Call Prices
def bs_call(S, K, T, r, sigma):
    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    return S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)

# Extract parameters
S = target_df['underlying_price'].iloc[0]
T = target_df['days_to_expiration'].iloc[0] / 365.25
r = 0.045 # Approximate risk-free rate (4.5%)

# Group by strike to average out call/put IV discrepancies
strikes_data = target_df.groupby('strike')['mark_iv'].mean().sort_index() / 100.0
strikes = strikes_data.index.values
ivs = strikes_data.values

# 4. Fit a smooth Cubic Spline across the Volatility Smile
cs = CubicSpline(strikes, ivs, extrapolate=True)

# Define a fine grid of strikes for numerical differentiation
strike_grid = np.linspace(min(strikes), max(strikes), 2000)
dK = strike_grid[1] - strike_grid[0]
smooth_ivs = cs(strike_grid)

# Calculate smooth Call option prices across the grid
call_prices = np.array([bs_call(S, K, T, r, sig) for K, sig in zip(strike_grid, smooth_ivs)])

# 5. Breeden-Litzenberger: Second numerical derivative for PDF
# f(K) = exp(r*T) * (C(K+dK) - 2C(K) + C(K-dK)) / dK^2
pdf = np.exp(r * T) * np.gradient(np.gradient(call_prices, dK), dK)

# Normalize PDF ensuring probabilities sum up to 1 (accounts for numerical tail truncation)
pdf = np.clip(pdf, 0, None) # Remove tiny negative values from spline artifacts
pdf /= np.sum(pdf * dK)

# 6. Calculate cumulative probability of going below $50,000
target_barrier = 50000
below_barrier_mask = strike_grid <= target_barrier
prob_below_50k = np.sum(pdf[below_barrier_mask] * dK)

print("\n--- RESULTS ---")
print(f"Current Bitcoin Price: ${S:,.2f}")
print(f"Market-Implied Probability of BTC being BELOW $50k at expiry: {prob_below_50k * 100:.2f}%")
print(f"Market-Implied Probability of BTC being ABOVE $50k at expiry: {(1 - prob_below_50k) * 100:.2f}%")