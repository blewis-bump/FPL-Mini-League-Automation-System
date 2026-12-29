import gspread
import pandas as pd

SHEET_ID = "1LO9mskPWBW-6gg7ud9GWlsTPFQQWZ3Ybm6rWWLUA_BQ"

# sign in as the service account using the JSON key
client = gspread.service_account(filename="service_account.json")

spreadsheet = client.open_by_key(SHEET_ID)

# get the tab called "Test", or create it if it doesn't exist
try:
    worksheet = spreadsheet.worksheet("Test")
except gspread.WorksheetNotFound:
    worksheet = spreadsheet.add_worksheet(title="Test", rows=100, cols=20)

# small DataFrame to write
df = pd.DataFrame({
    "Manager": ["Eric M", "U Paul", "Dylan K"],
    "Team": ["Kigali Kings", "Volcano", "Virunga-Warage"],
    "Total": [512, 110, 600],
})

# turn the DataFrame into rows: a header row, then one list per row
rows = [df.columns.tolist()] + df.values.tolist()

# overwrite: clear the tab, then write starting at A1
worksheet.clear()
worksheet.update(values=rows, range_name="A1")

print("Done! Open your Google Sheet and look at the 'Test' tab.")