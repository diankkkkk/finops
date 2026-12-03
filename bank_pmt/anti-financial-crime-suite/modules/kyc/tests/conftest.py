import os

# kyc.app.main registers the usage tracker at import: keep the tests off the network.
os.environ.setdefault("DBDEMOS_TRACKER_DISABLED", "1")
