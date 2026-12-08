"""Keep the test suite isolated from developer databases and credentials."""

import os


# Test modules create app instances during import, before fixtures run. Set this
# before those imports so backend/.env cannot route tests to a live database.
os.environ["DATABASE_URL"] = ""
