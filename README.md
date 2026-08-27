# WiFi CSI Intrusion Detection System

A privacy-preserving indoor intrusion detection system that uses Wi-Fi Channel State Information (CSI) to detect human presence and movement without relying on cameras.

## Overview

Traditional surveillance systems often depend on cameras or wearable sensors. This project explores an alternative approach using Wi-Fi Channel State Information (CSI).

Changes in the wireless environment caused by human movement can affect CSI values. The system processes these changes and uses them for intrusion detection.

## Features

- Privacy-focused intrusion detection
- Wi-Fi CSI-based sensing approach
- Empty-room and intrusion data simulation
- Detection logic and API backend
- Web-based monitoring dashboard
- Automated testing structure

## Project Structure

```text
CSI/
├── api/
│   └── csi_dashboard/
├── simulator/
│   ├── empty_room.csv
│   ├── intrusion.csv
│   └── simulate_csi.py
├── src/
├── tests/
│   └── test_routes.py
├── conftest.py
├── requirements.txt
└── README.md




