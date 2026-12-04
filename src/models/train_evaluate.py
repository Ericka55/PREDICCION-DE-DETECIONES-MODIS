"""Temporal comparison of models predicting recorded MODIS detections, not wildfires."""
from pathlib import Path
import json
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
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

def main():
    for p in [OUT, MODELS, FIG, REPORTS]: p.mkdir(parents=True, exist_ok=True)
    data = pd.read_parquet(INPUT).sort_values(["week", "cell_id"]).reset_index(drop=True)
    FEATURES[:] = [feature for feature in FEATURES if feature in data.columns]
    data["week_sin"] = np.sin(2*np.pi*data.week_of_year/52.1775)
    data["week_cos"] = np.cos(2*np.pi*data.week_of_year/52.1775)
    weeks = np.array(sorted(data.week.unique()))
    train_end, valid_end = weeks[int(len(weeks)*.70)], weeks[int(len(weeks)*.85)]
    train = data.week < train_end
    valid = (data.week >= train_end) & (data.week < valid_end)
    test = data.week >= valid_end
    X_train, y_train = data.loc[train, FEATURES], data.loc[train, TARGET]
    cv = []
    tw = np.array(sorted(data.loc[train, "week"].unique()))
    all_train_weeks = data.loc[train, "week"].to_numpy()
    for a, b in [(int(len(tw)*.65), int(len(tw)*.82)), (int(len(tw)*.82), len(tw))]:
        lower, upper = tw[a], tw[b-1] if b > a else tw[a]
        cv.append((np.flatnonzero(all_train_weeks < lower),
                   np.flatnonzero((all_train_weeks >= lower) & (all_train_weeks <= upper))))
    ratio = (len(y_train)-int(y_train.sum())) / max(int(y_train.sum()), 1)
    candidates = {
      "logistic_regression": (Pipeline([("impute", SimpleImputer(strategy="median")),
         ("scale", StandardScaler()), ("model", LogisticRegression(class_weight="balanced", max_iter=1000, solver="liblinear"))]),
         {"model__C": [0.1, 1.0, 10.0]}),
      "random_forest": (Pipeline([("impute", SimpleImputer(strategy="median")),
         ("model", RandomForestClassifier(class_weight="balanced_subsample", n_jobs=1, random_state=42, min_samples_leaf=10))]),
         {"model__n_estimators": [100], "model__max_depth": [8, 14]}),
      "xgboost": (Pipeline([("impute", SimpleImputer(strategy="median")),
         ("model", XGBClassifier(objective="binary:logistic", eval_metric="aucpr", scale_pos_weight=ratio,
          n_jobs=1, random_state=42, tree_method="hist"))]),
         {"model__n_estimators": [100, 200], "model__max_depth": [3, 5], "model__learning_rate": [0.05]})
    }
    score_rows, prediction_frames, cv_scores, best_params_all, fitted = [], [], {}, {}, {}
    for name, (pipe, params) in candidates.items():
        search = GridSearchCV(pipe, params, scoring="average_precision", cv=cv, n_jobs=1, refit=True, error_score="raise")
        search.fit(X_train, y_train)
        fitted[name], cv_scores[name] = search.best_estimator_, float(search.best_score_)
        best_params_all[name] = search.best_params_
        joblib.dump(search.best_estimator_, MODELS / f"{name}.joblib")
        pd.DataFrame(search.cv_results_).to_csv(REPORTS / f"{name}_tuning.csv", index=False)
        print(f"{name}: CV AP={search.best_score_:.5f}; params={search.best_params_}", flush=True)
        for split, mask in [("validation", valid), ("test", test)]:
            X, y = data.loc[mask, FEATURES], data.loc[mask, TARGET].to_numpy()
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
    metrics = pd.DataFrame(score_rows)
    metrics.to_csv(REPORTS / "model_metrics.csv", index=False)
    pred_all = pd.concat(prediction_frames, ignore_index=True)
    pred_all.to_parquet(OUT / "model_predictions.parquet", index=False)
    validation_ap = {r["model"]: float(r["pr_auc_average_precision"]) for r in score_rows if r["split"] == "validation"}
    # Choose on the untouched temporal validation interval; keep the recent test only for final reporting.
    winner = max(validation_ap, key=validation_ap.get)
    estimator = fitted[winner].named_steps["model"]
    if hasattr(estimator, "feature_importances_"):
        imp = pd.DataFrame({"feature":FEATURES,"importance":estimator.feature_importances_}).sort_values("importance",ascending=False)
        value_col = "importance"
    else:
        imp = pd.DataFrame({"feature":FEATURES,"coefficient":estimator.coef_[0],"importance":np.abs(estimator.coef_[0])}).sort_values("importance",ascending=False)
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
    for name, (pipe, _) in candidates.items():
        geo_model = pipe.set_params(**best_params_all[name])
        geo_model.fit(data.loc[geographic_train, FEATURES], data.loc[geographic_train, TARGET])
        gy = data.loc[geographic_test, TARGET].to_numpy()
        gp = geo_model.predict_proba(data.loc[geographic_test, FEATURES])[:, 1]
        pred = (gp >= .5).astype(int)
        geo_rows.append({"model":name,"train_spatial_region":"longitude < median cell longitude",
          "test_spatial_region":"longitude >= median cell longitude","longitude_cut":east_cut,
          "n":int(len(gy)),"prevalence":float(gy.mean()),"accuracy":float(accuracy_score(gy,pred)),
          "precision":float(precision_score(gy,pred,zero_division=0)),"recall":float(recall_score(gy,pred,zero_division=0)),
          "f1":float(f1_score(gy,pred,zero_division=0)),"roc_auc":float(roc_auc_score(gy,gp)),
          "pr_auc_average_precision":float(average_precision_score(gy,gp)),"brier_score":float(brier_score_loss(gy,gp)),
          "confusion_matrix_tn_fp_fn_tp":confusion_matrix(gy,pred,labels=[0,1]).tolist()})
    pd.DataFrame(geo_rows).to_csv(REPORTS/"geographic_holdout_metrics.csv",index=False)
    summary={"target":"detección MODIS registrada en la siguiente semana y celda; no incendio confirmado",
      "grid":"0.5 grados latitud x 0.625 grados longitud","horizon_days":7,
      "train_through_exclusive":str(train_end),"validation_through_exclusive":str(valid_end),"test_from":str(valid_end),
      "cv":"2 expanding temporal folds; all cells from each week remain in one fold",
      "selection_metric":"average precision on the temporal validation period; recent test not used for selection",
      "cv_average_precision":cv_scores,"validation_average_precision":validation_ap,"selected_model":winner,
      "geographic_holdout":"eastern half of cells held out from training, tested in the same recent test period; see geographic_holdout_metrics.csv",
      "caveat":"No hay datos de oportunidad de observación ni cielo despejado por celda. Las métricas son para registros detectados y pueden reflejar vacíos de observación."}
    (REPORTS/"modeling_summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__": main()
