"""
run.py

Local development entry point for the CSI intrusion dashboard API.

Run with:
    python run.py

This binds to localhost only. There is no authentication yet, so this
service should not be exposed beyond a trusted local network.
"""

from csi_dashboard import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
