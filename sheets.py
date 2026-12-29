"""Everything that talks to Google Sheets: signing in with a service account and writing tables to tabs."""

import json
import os

import gspread


# The service account key you downloaded from Google Cloud Console.
# Keep it next to the code and NEVER commit it to GitHub (add it to .gitignore).
CREDENTIALS_FILE = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json")


def connect(sheet_id, credentials_file=CREDENTIALS_FILE):
    """
    Sign in as the service account and open the spreadsheet.
    sheet_id is the long code in the sheet's URL:
      https://docs.google.com/spreadsheets/d/<sheet_id>/edit
    The sheet must be shared with the service account's email address.
    """
    client = gspread.service_account(filename=credentials_file)
    return client.open_by_key(sheet_id)


def get_or_create_tab(spreadsheet, title):
    """Return the tab called `title`, creating it if it doesn't exist yet."""
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title=title, rows=100, cols=20)


def dataframe_to_rows(df):
    """
    A header row followed by one list per table row, in plain Python types.
    Going through JSON turns pandas/numpy numbers into normal numbers
    and empty cells (NaN) into None, which Google Sheets shows as blank.
    """
    return [df.columns.tolist()] + json.loads(df.to_json(orient="values"))


def write_table(spreadsheet, title, df):
    """Replace everything in tab `title` with the table `df`."""
    tab = get_or_create_tab(spreadsheet, title)
    tab.clear()
    if df.empty:
        tab.update(values=[["No data yet."]], range_name="A1")
    else:
        tab.update(values=dataframe_to_rows(df), range_name="A1")


def write_tables(spreadsheet, tables):
    """Write every table in `tables` (a dict of tab title -> DataFrame) to its own tab."""
    for title, df in tables.items():
        write_table(spreadsheet, title, df)