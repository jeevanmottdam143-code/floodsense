# FloodSense — Project Report
## 1. Introduction & Abstract
Web platform for urban flood risk monitoring, vulnerable-building identification, alerts, evacuation support and incident management.
## 2. Problem Statement
Urban flooding from heavy rain, poor/blocked drainage, low-lying terrain and lack of centralized, geo-visual information.
## 3. Objectives
Monitor rainfall; estimate risk; map zones; identify vulnerable buildings; generate alerts; suggest shelters; track incidents; report analytics.
## 4. System Design
React (Leaflet, Recharts) -> Flask REST + SocketIO -> SQLite (users, zones, buildings, drainage, shelters, incidents, routes, teams, audit_logs) and MongoDB (rainfall, alerts, predictions, sensor readings). MongoDB falls back to memory if unavailable.
## 5. Methodology
R = 0.30P + 0.20A + 0.20E + 0.20D + 0.10H (inputs normalized 0-100; weights are design assumptions). Levels: 0-24 Low, 25-49 Moderate, 50-74 High, 75-100 Critical. A RandomForest demo model is trained on SYNTHETIC data labelled by this formula plus noise (holdout accuracy 0.831); it demonstrates the pipeline only and says nothing about real-world accuracy.
## 6. Implementation
Dashboard, map, prediction, rainfall, drainage, vulnerable buildings, alerts, evacuation (nearest non-high-risk shelter by straight-line distance, road closures), incidents + response teams, reports, user management with RBAC (signed 8h tokens, hashed passwords) and audit logs.
## 7. Testing (executed)
pytest: 5 tests passed. Frontend production build succeeded. Live server smoke test (login, rainfall, predict, socket.io handshake) executed. NOT executed: Docker build, real MongoDB, browser UI testing, load/security testing.
## 8. Limitations & Future Work
Simulated data; unvalidated scoring; straight-line evacuation distances; no rate limiting/HTTPS; no SMS. Future: live weather API, IoT sensors, satellite imagery, validated forecasting models, SMS, mobile app.
