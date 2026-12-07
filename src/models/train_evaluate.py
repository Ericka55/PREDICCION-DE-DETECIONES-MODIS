"""Temporal comparison of models predicting recorded MODIS detections, not wildfires."""
from pathlib import Path
from importlib.metadata import version
import json
import platform
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import GridSearchCV
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, average_precision_score, confusion_matrix, brier_score_loss,
    roc_curve, precision_recall_curve)
from sklearn.calibration import calibration_curve
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "data_processed" / "modeling" / "weekly_detection_panel.parquet"
OUT, MODELS, FIG, REPORTS = [ROOT / p for p in ("data_processed/modeling", "models", "figures", "reports")]
FEATURES = ["latitude", "longitude", "week_sin", "week_cos", "year",
            "detections_1w", "detections_4w", "detections_12w", "frp_4w", "frp_max_4w",
            "terra_4w", "aqua_4w", "temperature_c", "precipitation_mm", "relative_humidity_pct"]
FEATURES += [f"landcover_{code}_fraction" for code in [10,20,30,40,50,60,70,80,90,95,100]]
TARGET = "target_detected_next_week"

def temporal_folds(training):
    weeks = np.sort(training.week.unique())
    row_weeks = training.week.to_numpy()
    for start, stop in [(int(len(weeks)*.65), int(len(weeks)*.82)),
                        (int(len(weeks)*.82), len(weeks))]:
        yield (np.flatnonzero(row_weeks < weeks[start - 1]),
               np.flatnonzero((row_weeks >= weeks[start]) & (row_weeks <= weeks[stop - 1])))


def fit_search(pipe, params, training, features):
    search = GridSearchCV(clone(pipe), params, scoring="average_precision",
                          cv=list(temporal_folds(training)), n_jobs=1,
                          refit=True, error_score="raise")
    return search.fit(training[features], training[TARGET])


def baseline_scores(training, evaluation):
    seasonal_rate = training.groupby("week_of_year")[TARGET].mean()
    return {
        "persistencia": evaluation.detections_1w.gt(0).to_numpy(dtype=float),
        "frecuencia_estacional": evaluation.week_of_year.map(seasonal_rate)
            .fillna(training[TARGET].mean()).to_numpy(dtype=float),
    }


def main():
    for p in [OUT, MODELS, FIG, REPORTS]: p.mkdir(parents=True, exist_ok=True)
    data = pd.read_parquet(INPUT).sort_values(["week", "cell_id"]).reset_index(drop=True)
    if "target_week_complete" not in data:
        raise RuntimeError("Reconstruye el panel con src/features/build_model_table.py.")
    data = data.loc[data.target_week_complete].reset_index(drop=True)
    data[TARGET] = data[TARGET].astype(int)
    data["week_sin"] = np.sin(2*np.pi*data.week_of_year/52.1775)
    data["week_cos"] = np.cos(2*np.pi*data.week_of_year/52.1775)
    features = [feature for feature in FEATURES if feature in data.columns]
    weeks = np.array(sorted(data.week.unique()))
    train_end, valid_end = weeks[int(len(weeks)*.70)], weeks[int(len(weeks)*.85)]
    gap = pd.Timedelta(days=7)
    train = data.week < train_end - gap
    valid = (data.week >= train_end) & (data.week < valid_end - gap)
    test = data.week >= valid_end
    training = data.loc[train]
    candidates = {
      "logistic_regression": (Pipeline([("impute", SimpleImputer(strategy="median")),
         ("scale", StandardScaler()), ("model", LogisticRegression(class_weight="balanced", max_iter=1000, solver="liblinear"))]),
         {"model__C": [0.1, 1.0, 10.0]}),
      "random_forest": (Pipeline([("impute", SimpleImputer(strategy="median")),
         ("model", RandomForestClassifier(class_weight="balanced_subsample", n_jobs=1, random_state=42, min_samples_leaf=10))]),
         {"model__n_estimators": [100], "model__max_depth": [8, 14]}),
      "xgboost": (Pipeline([("impute", SimpleImputer(strategy="median")),
         ("model", XGBClassifier(objective="binary:logistic", eval_metric="aucpr",
          n_jobs=1, random_state=42, tree_method="hist"))]),
         {"model__n_estimators": [100, 200], "model__max_depth": [3, 5], "model__learning_rate": [0.05], "model__scale_pos_weight": [1, 3]})
    }
    score_rows, prediction_frames, cv_scores, fitted = [], [], {}, {}
    for name, (pipe, params) in candidates.items():
        search = fit_search(pipe, params, training, features)
        fitted[name], cv_scores[name] = search.best_estimator_, float(search.best_score_)
        joblib.dump(search.best_estimator_, MODELS / f"{name}.joblib")
        pd.DataFrame(search.cv_results_).to_csv(REPORTS / f"{name}_tuning.csv", index=False)
        print(f"{name}: CV AP={search.best_score_:.5f}; params={search.best_params_}", flush=True)
        for split, mask in [("validation", valid), ("test", test)]:
            X, y = data.loc[mask, features], data.loc[mask, TARGET].to_numpy()
            prob = search.best_estimator_.predict_proba(X)[:, 1]
            pred = (prob >= .5).astype(int)
            score_rows.append({"model":name,"split":split,"n":len(y),"prevalence":float(y.mean()),
             "accuracy":accuracy_score(y,pred),"precision":precision_score(y,pred,zero_division=0),
             "recall":recall_score(y,pred,zero_division=0),"f1":f1_score(y,pred,zero_division=0),
             "roc_auc":roc_auc_score(y,prob) if len(np.unique(y))>1 else None,
             "pr_auc_average_precision":average_precision_score(y,prob),"brier_score":brier_score_loss(y,prob),
             "confusion_matrix_tn_fp_fn_tp":confusion_matrix(y,pred,labels=[0,1]).tolist(),"threshold":.5})
            prediction_frames.append(pd.DataFrame({"week":data.loc[mask,"week"].values,
             "cell_id":data.loc[mask,"cell_id"].values,"model":name,"split":split,
             "observed_detection_next_week":y,"probability_recorded_detection":prob,"predicted_at_0_5":pred}))
    baseline_rows = []
    for split, mask in [("validation", valid), ("test", test)]:
        evaluation = data.loc[mask]
        y = evaluation[TARGET].to_numpy()
        for name, scores in baseline_scores(training, evaluation).items():
            baseline_rows.append({
                "baseline": name, "split": split, "n": len(y), "prevalence": y.mean(),
                "pr_auc_average_precision": average_precision_score(y, scores),
                "roc_auc": roc_auc_score(y, scores), "brier_score": brier_score_loss(y, scores),
            })
    pd.DataFrame(baseline_rows).to_csv(REPORTS / "baseline_metrics.csv", index=False)
    metrics = pd.DataFrame(score_rows)
    metrics.to_csv(REPORTS / "model_metrics.csv", index=False)
    pred_all = pd.concat(prediction_frames, ignore_index=True)
    pred_all.to_parquet(OUT / "model_predictions.parquet", index=False)
    validation_ap = {r["model"]: float(r["pr_auc_average_precision"]) for r in score_rows if r["split"] == "validation"}
    # Choose on the untouched temporal validation interval; keep the recent test only for final reporting.
    winner = max(validation_ap, key=validation_ap.get)
    estimator = fitted[winner].named_steps["model"]
    if hasattr(estimator, "feature_importances_"):
        imp = pd.DataFrame({"feature":features,"importance":estimator.feature_importances_}).sort_values("importance",ascending=False)
        value_col = "importance"
    else:
        imp = pd.DataFrame({"feature":features,"coefficient":estimator.coef_[0],"importance":np.abs(estimator.coef_[0])}).sort_values("importance",ascending=False)
        value_col = "importance"
    imp.to_csv(REPORTS / "feature_importance.csv", index=False)
    fig, ax = plt.subplots(figsize=(8,5)); top=imp.head(12).sort_values(value_col)
    ax.barh(top.feature,top[value_col],color="#7b2434"); ax.set(xlabel="Importancia / magnitud del coeficiente",title=f"Variables asociadas: {winner}")
    fig.tight_layout(); fig.savefig(FIG/"feature_importance.png",dpi=180); plt.close(fig)
    fig, axes = plt.subplots(1,2,figsize=(11,4.5))
    for name in candidates:
        sub=pred_all[(pred_all.model==name)&(pred_all.split=="test")]
        y=sub.observed_detection_next_week.to_numpy(); prob=sub.probability_recorded_detection.to_numpy()
        fpr,tpr,_=roc_curve(y,prob); precision,recall,_=precision_recall_curve(y,prob)
        axes[0].plot(fpr,tpr,label=name); axes[1].plot(recall,precision,label=name)
    axes[0].plot([0,1],[0,1],":",color="gray"); axes[0].set(xlabel="False Positive Rate",ylabel="Recall",title="ROC (test)")
    axes[1].set(xlabel="Recall",ylabel="Precision",title="Precision-Recall (test)")
    for ax in axes: ax.grid(alpha=.2); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIG/"model_curves_test.png",dpi=180); plt.close(fig)
    sub=pred_all[(pred_all.model==winner)&(pred_all.split=="test")]
    frac,mean=calibration_curve(sub.observed_detection_next_week,sub.probability_recorded_detection,n_bins=10,strategy="quantile")
    fig,ax=plt.subplots(figsize=(5,5)); ax.plot([0,1],[0,1],":",color="gray"); ax.plot(mean,frac,marker="o",color="#7b2434")
    ax.set(xlabel="Probabilidad predicha media",ylabel="Fracción observada",title=f"Calibración test: {winner}"); ax.grid(alpha=.2)
    fig.tight_layout(); fig.savefig(FIG/"calibration_test.png",dpi=180); plt.close(fig)
    # Supplementary geographical holdout: reserve all eastern cells and fit only on western-cell training data.
    east_cut = float(data.longitude.median())
    geographic_test = test & (data.longitude >= east_cut)
    geographic_train = train & (data.longitude < east_cut)
    geo_rows = []
    for name, (pipe, params) in candidates.items():
        geo_search = fit_search(pipe, params, data.loc[geographic_train], features)
        geo_model = geo_search.best_estimator_
        gy = data.loc[geographic_test, TARGET].to_numpy()
        gp = geo_model.predict_proba(data.loc[geographic_test, features])[:, 1]
        pred = (gp >= .5).astype(int)
        geo_rows.append({"model":name,"train_spatial_region":"longitude < median cell longitude",
          "test_spatial_region":"longitude >= median cell longitude","longitude_cut":east_cut, "best_params":json.dumps(geo_search.best_params_),
          "n":int(len(gy)),"prevalence":float(gy.mean()),"accuracy":float(accuracy_score(gy,pred)),
          "precision":float(precision_score(gy,pred,zero_division=0)),"recall":float(recall_score(gy,pred,zero_division=0)),
          "f1":float(f1_score(gy,pred,zero_division=0)),"roc_auc":float(roc_auc_score(gy,gp)),
          "pr_auc_average_precision":float(average_precision_score(gy,gp)),"brier_score":float(brier_score_loss(gy,gp)),
          "confusion_matrix_tn_fp_fn_tp":confusion_matrix(gy,pred,labels=[0,1]).tolist()})
    pd.DataFrame(geo_rows).to_csv(REPORTS/"geographic_holdout_metrics.csv",index=False)
    summary={"target":"detección MODIS registrada en la siguiente semana y celda; no incendio confirmado",
      "grid":"0.5 grados latitud x 0.625 grados longitud","horizon_days":7,
      "train_through_exclusive":str(train_end-gap),"validation_from":str(train_end),
      "validation_through_exclusive":str(valid_end-gap),"test_from":str(valid_end),
      "evaluation_protocol":2,"features":features,"last_labeled_predictor_week":str(data.week.max().date()),
      "cv":"2 expanding temporal folds; whole weeks with a one-week gap between fit and evaluation",
      "selection_metric":"average precision on the temporal validation period; recent test not used for selection",
      "cv_average_precision":cv_scores,"validation_average_precision":validation_ap,"selected_model":winner,
      "geographic_holdout":"eastern cells excluded from tuning and fitting, tested in the same recent test period; see geographic_holdout_metrics.csv",
      "caveat":"No hay datos de oportunidad de observación ni cielo despejado por celda. Las métricas son para registros detectados y pueden reflejar vacíos de observación."}
    (REPORTS/"modeling_summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf-8")
    packages = ("pandas", "numpy", "scikit-learn", "xgboost", "matplotlib",
                "pyarrow", "requests", "shapely", "rasterio", "python-docx",
                "reportlab", "Pillow", "streamlit", "scipy", "joblib", "lxml")
    environment = {"python": platform.python_version(),
                   **{name: version(name) for name in packages}}
    (REPORTS / "environment_versions.json").write_text(
        json.dumps(environment, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__": main()
