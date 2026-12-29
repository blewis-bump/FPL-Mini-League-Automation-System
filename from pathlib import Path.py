from pathlib import Path
import gspread

KEY_FILE = Path(__file__).parent / "service_account.json"
client = gspread.service_account(filename=KEY_FILE)