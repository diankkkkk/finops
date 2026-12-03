# Databricks notebook source
import pandas as pd
import numpy as np
from datetime import datetime

# COMMAND ----------

dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "front-to-back-office-collaboration")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

dst_schema = f"`{catalog}`.`{schema}`"
asset_holding_tbl = "asset_holdings"
positions_tbl = "positions"
transactions_tbl = "transcations"
portfolio_tbl = "portfolios"

# COMMAND ----------

# --- Asset and portfolio tables (written by setup/generate_reference_data.py) ---
asset_holdings = spark.table(dst_schema + "." + asset_holding_tbl).toPandas()
asset_holdings = asset_holdings[asset_holdings['AssetID']!= 'Cash']
portfolios = spark.table(dst_schema + "." + portfolio_tbl).toPandas()

# --- Set up simulation parameters ---
date_chosen = datetime(2025, 10, 1).date()
positions = []
pos_id = 1

# --- Simulate positions ---
for _, p_row in portfolios.iterrows():
    for _, a_row in asset_holdings.iterrows():
        if np.random.uniform(0, 1) < 0.7:
            continue
        if p_row['PortfolioID']< 'PF010' and a_row['Sector'] == 'Private':
            continue
        if p_row['ClientType'] == 'Insurance' and a_row['Asset_Class'] == 'Equity':
            continue
        AssetID = a_row['AssetID']
        PortfolioID = p_row['PortfolioID']
        QuantityHeld = int(np.random.uniform(100, 1000))
        UnitPrice = (
            float(np.random.uniform(50, 200)) if a_row['Asset_Class'] == 'Equity'
            else float(np.random.uniform(850, 1100))
        )
        FXRateAtEntry = 1.0
        MarketValLocal = QuantityHeld * UnitPrice
        MarketValUSD = MarketValLocal 
        MTMBookValue = MarketValUSD * (
            np.random.uniform(0.8, 1.4) if a_row['Asset_Class'] == 'Equity' else np.random.uniform(0.96, 1.03)
        )
        AdjBookValue = MTMBookValue * 0.97

        positions.append({
            'PositionID': f'POS{pos_id:06d}',
            'PortfolioID': PortfolioID,
            'AssetID': AssetID,
            'PositionDate': date_chosen,
            'PositionType': 'BOD',
            'QuantityHeld': QuantityHeld,
            'UnitPrice': UnitPrice,
            'MarketValUSD': MarketValUSD,
            'FXRateAtEntry': FXRateAtEntry,
            'MarketValLocal': MarketValLocal,
            'MTMBookValue': MTMBookValue,
            'AdjBookValue': AdjBookValue
        })
        pos_id += 1

# --- Simulate a beginning cash balance for each portfolio ---
for _, p_row in portfolios.iterrows():
    cash_balance = float(np.random.uniform(0, 100000))
    positions.append({
        'PositionID': f'POS{pos_id:06d}',
        'PortfolioID': p_row['PortfolioID'],
        'AssetID': 'Cash',
        'PositionDate': date_chosen,
        'PositionType': 'BOD',
        'QuantityHeld': 1,
        'UnitPrice': cash_balance,
        'MarketValUSD': cash_balance,
        'FXRateAtEntry': 1.0,
        'MarketValLocal': cash_balance,
        'MTMBookValue': cash_balance,
        'AdjBookValue': cash_balance
    })
    pos_id += 1

# --- Create a DataFrame for positions and view results ---
positions_df = pd.DataFrame(positions)
print(positions_df)

# COMMAND ----------

import pandas as pd
import random
from datetime import datetime, timedelta

# Simulate transactions for 5/2/2025
trade_types = ["Buy", "Sell"]
trade_data = []
new_positions = positions

# Initialize cash balances for each portfolio
cash_balances = {}
for portfolio_id in positions_df['PortfolioID'].unique():
    # Get cash position if exists, otherwise initialize with a default amount
    cash_position = positions_df[(positions_df['PortfolioID'] == portfolio_id) & 
                                  (positions_df['AssetID'] == 'Cash')]
    if not cash_position.empty:
        cash_balances[portfolio_id] = cash_position.iloc[0]['MarketValUSD']
    else:
        # Initialize with a default cash balance (e.g., $1,000,000)
        cash_balances[portfolio_id] = 1000000.0

for trade_date in pd.date_range(start="2025-10-01", end="2026-01-31"):
  print(f"Processing transactions for {trade_date}")
  return_dict = {}
  for _, a_row in asset_holdings.iterrows():
    AssetID = a_row['AssetID']
    return_dict[AssetID] = np.random.normal(1.0008, 0.02) if AssetID.startswith('EQ') else np.random.normal(1.0001, 0.001)

  # PositionDate mixes datetime.date and Timestamp values; pandas 2.x never equates those, so normalize before comparing
  for idx, pos in positions_df[pd.to_datetime(positions_df['PositionDate'])==trade_date].iterrows():
      PortfolioID = pos["PortfolioID"]
      AssetID = pos["AssetID"]
      
      # Skip cash positions in transaction logic
      if AssetID == 'Cash':
          continue
          
      QuantityHeld = pos["QuantityHeld"]
      UnitPrice = pos["UnitPrice"]
      
      # Decide randomly to buy or sell (ensuring only assets held can be sold)
      trade_type = random.choice(trade_types if QuantityHeld > 0 else ["Buy"])
      
      # TradeQty and trade logic
      if trade_type == "Sell":
          trade_qty = random.randint(1, int(QuantityHeld) // 2) if QuantityHeld >= 2 else int(QuantityHeld) # sell up to half only
          new_qty = QuantityHeld - trade_qty
      else:
          if cash_balances[PortfolioID] < UnitPrice * 1.1:
              trade_qty = 0
          else:
            trade_qty = random.randint(1, max(int(np.floor(cash_balances[PortfolioID] / UnitPrice)) // 2, 1))
          new_qty = QuantityHeld + trade_qty
      
      if trade_qty == 0:
          continue

      trade_value = trade_qty * UnitPrice
      fee = round(trade_value * 0.002, 2)  # e.g., 0.2% fee
      
      # Check cash balance before executing Buy transaction
      if trade_type == "Buy":
          total_cost = trade_value + fee
          if cash_balances[PortfolioID] < total_cost:
              # Skip this transaction if insufficient cash
              print(f"Skipping Buy transaction for {PortfolioID} - {AssetID} on {trade_date}: Insufficient cash (${cash_balances[PortfolioID]:.2f} < ${total_cost:.2f})")
              continue
      
      # Update cash balance
      if trade_type == "Buy":
          cash_balances[PortfolioID] -= (trade_value + fee)
      else:  # Sell
          cash_balances[PortfolioID] += (trade_value - fee)
      
      multiplier = new_qty / QuantityHeld if QuantityHeld > 0 else 1

      trade_data.append({
          "TradeKey": f"TR{idx+1:05d}",
          "TradeDate": trade_date,
          "PortfolioID": PortfolioID,
          "AssetID": AssetID,
          "TradeType": trade_type,
          "TradeQty": trade_qty,
          "TradeValueLocal": trade_value,
          "TradeValueUSD": trade_value,
          "FeeAmountLocal": fee,
          "FeeAmountUSD": fee
      })

      # Insert updated position
      new_positions.append({
            'PositionID': f'POS{pos_id:06d}',
            'PortfolioID': PortfolioID,
            'AssetID': AssetID,
            'PositionDate': trade_date,
            'PositionType': 'EOD',
            'QuantityHeld': new_qty,
            'UnitPrice': UnitPrice,
            'MarketValUSD': pos["MarketValUSD"] * multiplier,
            'FXRateAtEntry': FXRateAtEntry,
            'MarketValLocal': new_qty * UnitPrice,
            'MTMBookValue': pos["MTMBookValue"] + trade_value * (-1 if trade_type == "Sell" else 1),
            'AdjBookValue': pos["AdjBookValue"] + trade_value * (-1 if trade_type == "Sell" else 1)
          # Add similar columns as original positions if needed
      })
      pos_id += 1      
      ret = return_dict[AssetID]
      new_positions.append({
            'PositionID': f'POS{pos_id:06d}',
            'PortfolioID': PortfolioID,
            'AssetID': AssetID,
            'PositionDate': (trade_date + timedelta(days=1)),
            'PositionType': 'BOD',
            'QuantityHeld': new_qty,
            'UnitPrice': UnitPrice * ret,
            'MarketValUSD': pos["MarketValUSD"] * multiplier * ret,
            'FXRateAtEntry': FXRateAtEntry,
            'MarketValLocal': new_qty * UnitPrice * ret,
            'MTMBookValue': pos["MTMBookValue"] + trade_value * (-1 if trade_type == "Sell" else 1),
            'AdjBookValue': pos["AdjBookValue"] + trade_value * (-1 if trade_type == "Sell" else 1)
      # Add similar columns as original positions if needed
      })
      pos_id += 1
  
  # Update cash positions in the positions table for this trade date
  for portfolio_id, cash_amount in cash_balances.items():
      # EOD cash position
      new_positions.append({
          'PositionID': f'POS{pos_id:06d}',
          'PortfolioID': portfolio_id,
          'AssetID': 'Cash',
          'PositionDate': trade_date,
          'PositionType': 'EOD',
          'QuantityHeld': 1,
          'UnitPrice': cash_amount,
          'MarketValUSD': cash_amount,
          'FXRateAtEntry': 1.0,
          'MarketValLocal': cash_amount,
          'MTMBookValue': cash_amount,
          'AdjBookValue': cash_amount
      })
      pos_id += 1
      
      # BOD cash position for next day
      new_positions.append({
          'PositionID': f'POS{pos_id:06d}',
          'PortfolioID': portfolio_id,
          'AssetID': 'Cash',
          'PositionDate': (trade_date + timedelta(days=1)),
          'PositionType': 'BOD',
          'QuantityHeld': 1,
          'UnitPrice': cash_amount,
          'MarketValUSD': cash_amount,
          'FXRateAtEntry': 1.0,
          'MarketValLocal': cash_amount,
          'MTMBookValue': cash_amount,
          'AdjBookValue': cash_amount
      })
      pos_id += 1

  transactions_df = pd.DataFrame(trade_data)
  positions_df = pd.DataFrame(new_positions)

print('--- Transactions ---')
print(transactions_df)
print('\n--- New Positions ---')
print(positions_df)

# COMMAND ----------

display(positions_df)

# COMMAND ----------

positions_df['PositionDate'] = pd.to_datetime(positions_df['PositionDate']).dt.date
spark.createDataFrame(positions_df).write.option("overwriteSchema", "true").mode("overwrite").saveAsTable(f"{dst_schema}.{positions_tbl}")
spark.createDataFrame(transactions_df).write.option("overwriteSchema", "true").mode("overwrite").saveAsTable(f"{dst_schema}.{transactions_tbl}")
