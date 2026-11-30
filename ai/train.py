"""Trains a demo RandomForest on SYNTHETIC data labelled by the rule-based score (+noise).
This is circular by design: it demonstrates the ML pipeline only. Replace with real labelled flood data."""
import sys, os, numpy as np, joblib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from risk import risk_score
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
rng = np.random.default_rng(42); n = 4000
X = np.c_[rng.uniform(0,150,n), rng.uniform(0,400,n), rng.uniform(0,60,n), rng.uniform(20,95,n), rng.integers(0,6,n)]
y = np.array([risk_score(*r) + rng.normal(0, 8) >= 50 for r in X]).astype(int)
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, random_state=1)
m = RandomForestClassifier(100, random_state=1).fit(Xtr, ytr)
print("holdout accuracy (synthetic data):", round(m.score(Xte, yte), 3))
joblib.dump(m, os.path.join(os.path.dirname(__file__), "models", "flood_rf.joblib"))
