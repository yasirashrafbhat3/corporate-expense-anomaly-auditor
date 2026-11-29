import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
import numpy as np
from src.feature_selection import select_features

def test_variance_filter_drops_constant():
    features = pd.DataFrame({"a":[1,1,1,1],"b":[1,2,3,4],"c":[5,6,7,8]})
    labels = pd.Series(["X","X","Y","Y"])
    result = select_features(features, labels, verbose=False)
    assert "a" in result["variance"]["dropped"]
    assert "b" in result["variance"]["kept"]

def test_pca_returns_components():
    features = pd.DataFrame(np.random.randn(100, 5), columns=["f1","f2","f3","f4","f5"])
    labels = pd.Series(np.random.choice(["A","B"], 100))
    result = select_features(features, labels, verbose=False)
    assert result["pca"]["n_components_total"] > 0
