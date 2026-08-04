import datetime
import os
import pickle

import pandas as pd
from sqlalchemy.orm import Session

from app.database.models import Lead, Interaction

try:
    import xgboost as xgb

    _ = xgb.XGBClassifier
    HAS_XGB = True

except Exception:
    xgb = None
    HAS_XGB = False


MODEL_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_FILE_PATH = os.path.join(
    MODEL_DIR,
    "lead_scorer.pkl",
)

FEATURE_COLUMNS = [
    "days_since_last_contact",
    "total_interactions",
    "avg_sentiment",
    "inbound_ratio",
    "employee_count",
]


def extract_features(
    lead: Lead,
    interactions: list,
) -> dict:
    """
    Extract lead-conversion features from CRM data.
    """

    now = datetime.datetime.utcnow()

    total_interactions = len(interactions)

    if total_interactions > 0:
        latest_interaction = max(
            interactions,
            key=lambda item: item.interaction_date,
        )

        latest_date = (
            latest_interaction
            .interaction_date
            .replace(tzinfo=None)
        )

        days_since_last_contact = (
            now - latest_date
        ).days

    else:
        days_since_last_contact = 365.0

    sentiment_map = {
        "positive": 1.0,
        "neutral": 0.0,
        "negative": -1.0,
    }

    if total_interactions > 0:
        avg_sentiment = sum(
            sentiment_map.get(
                interaction.sentiment,
                0.0,
            )
            for interaction in interactions
        ) / total_interactions

    else:
        avg_sentiment = 0.0

    if total_interactions > 0:
        inbound_count = sum(
            1
            for interaction in interactions
            if interaction.direction == "inbound"
        )

        inbound_ratio = (
            inbound_count / total_interactions
        )

    else:
        inbound_ratio = 0.0

    employee_count = (
        lead.employee_count
        if lead.employee_count is not None
        else 0
    )

    return {
        "days_since_last_contact": float(
            days_since_last_contact
        ),
        "total_interactions": float(
            total_interactions
        ),
        "avg_sentiment": float(
            avg_sentiment
        ),
        "inbound_ratio": float(
            inbound_ratio
        ),
        "employee_count": float(
            employee_count
        ),
    }


def prepare_dataset(
    db: Session,
) -> pd.DataFrame:
    """
    Build the model training dataset from CRM records.
    """

    leads = db.query(Lead).all()

    data = []

    for lead in leads:
        interactions = (
            db.query(Interaction)
            .filter(Interaction.lead_id == lead.id)
            .all()
        )

        features = extract_features(
            lead,
            interactions,
        )

        features["converted"] = (
            1 if lead.status == "converted" else 0
        )

        features["lead_id"] = str(lead.id)

        data.append(features)

    return pd.DataFrame(data)


def create_xgboost_model():
    """
    Create the canonical lead-scoring model.
    """

    if not HAS_XGB:
        raise RuntimeError(
            "XGBoost is required for lead scoring."
        )

    return xgb.XGBClassifier(
        n_estimators=100,
        max_depth=3,
        learning_rate=0.1,
        eval_metric="logloss",
        random_state=42,
    )


def train_lead_scorer(
    db: Session,
) -> dict:
    """
    Train and persist the XGBoost lead scorer.
    """

    from sklearn.metrics import (
        accuracy_score,
        roc_auc_score,
    )

    from sklearn.model_selection import (
        train_test_split,
    )

    df = prepare_dataset(db)

    if df.empty or len(df) < 10:
        return {
            "status": "error",
            "message": (
                "Not enough lead data to train model. "
                "Seed DB first."
            ),
        }

    X = df[FEATURE_COLUMNS]
    y = df["converted"]

    if len(y.unique()) < 2:
        return {
            "status": "error",
            "message": (
                "Training data must contain both converted "
                "and unconverted leads."
            ),
        }

    X_train, X_test, y_train, y_test = (
        train_test_split(
            X,
            y,
            test_size=0.2,
            random_state=42,
            stratify=y,
        )
    )

    model = create_xgboost_model()

    model.fit(
        X_train,
        y_train,
    )

    y_pred = model.predict(X_test)

    y_pred_proba = model.predict_proba(
        X_test
    )[:, 1]

    accuracy = accuracy_score(
        y_test,
        y_pred,
    )

    try:
        auc = roc_auc_score(
            y_test,
            y_pred_proba,
        )

    except ValueError:
        auc = 0.5

    model_artifact = {
        "model": model,
        "model_type": type(model).__name__,
        "feature_columns": FEATURE_COLUMNS,
    }

    os.makedirs(
        MODEL_DIR,
        exist_ok=True,
    )

    with open(
        MODEL_FILE_PATH,
        "wb",
    ) as model_file:
        pickle.dump(
            model_artifact,
            model_file,
        )

    print(
        "Lead scorer trained. "
        f"Model: {type(model).__name__}. "
        f"Accuracy: {accuracy:.4f}. "
        f"AUC: {auc:.4f}."
    )

    return {
        "status": "success",
        "model_type": type(model).__name__,
        "accuracy": float(accuracy),
        "auc": float(auc),
        "trained_samples": len(df),
    }


def load_model_artifact():
    """
    Load and validate the persisted lead scorer.
    """

    with open(
        MODEL_FILE_PATH,
        "rb",
    ) as model_file:
        artifact = pickle.load(model_file)

    if not isinstance(artifact, dict):
        raise ValueError(
            "Legacy lead scorer artifact detected."
        )

    required_keys = {
        "model",
        "model_type",
        "feature_columns",
    }

    missing_keys = (
        required_keys - artifact.keys()
    )

    if missing_keys:
        raise ValueError(
            "Invalid model artifact. Missing keys: "
            f"{sorted(missing_keys)}"
        )

    if artifact["feature_columns"] != FEATURE_COLUMNS:
        raise ValueError(
            "Model feature schema does not match "
            "the current scoring pipeline."
        )

    return artifact


def ensure_model(
    db: Session,
) -> dict | None:
    """
    Ensure a valid current XGBoost model exists.
    """

    if not os.path.exists(MODEL_FILE_PATH):
        print(
            "Lead scorer not found. "
            "Training XGBoost model..."
        )

        training_result = train_lead_scorer(db)

        if training_result["status"] == "error":
            print(
                "Model training failed: "
                f"{training_result['message']}"
            )

            return None

    try:
        artifact = load_model_artifact()

    except (
        ValueError,
        pickle.UnpicklingError,
        EOFError,
    ) as error:
        print(
            "Existing lead scorer is incompatible: "
            f"{error}"
        )

        print(
            "Retraining the lead scorer with "
            "the current XGBoost pipeline..."
        )

        training_result = train_lead_scorer(db)

        if training_result["status"] == "error":
            print(
                "Model retraining failed: "
                f"{training_result['message']}"
            )

            return None

        artifact = load_model_artifact()

    model = artifact["model"]

    if not isinstance(
        model,
        xgb.XGBClassifier,
    ):
        print(
            "Persisted model is not XGBClassifier. "
            "Retraining..."
        )

        training_result = train_lead_scorer(db)

        if training_result["status"] == "error":
            return None

        artifact = load_model_artifact()

    return artifact


def score_target_leads(
    db: Session,
    target_lead_ids: list,
) -> list:
    """
    Score and rank target leads by model output.
    """

    artifact = ensure_model(db)

    if artifact is None:
        return score_leads_heuristic(
            db,
            target_lead_ids,
        )

    model = artifact["model"]

    feature_columns = artifact[
        "feature_columns"
    ]

    print(
        "Scoring leads with model: "
        f"{artifact['model_type']}"
    )

    leads_to_score = (
        db.query(Lead)
        .filter(Lead.id.in_(target_lead_ids))
        .all()
    )

    scored_leads = []

    for lead in leads_to_score:
        interactions = (
            db.query(Interaction)
            .filter(Interaction.lead_id == lead.id)
            .all()
        )

        features = extract_features(
            lead,
            interactions,
        )

        feature_frame = pd.DataFrame(
            [
                {
                    column: features[column]
                    for column in feature_columns
                }
            ],
            columns=feature_columns,
        )

        prob = float(
            model.predict_proba(
                feature_frame
            )[0][1]
        )

        lead.conversion_probability = prob

        scored_leads.append(
            {
                "lead_id": str(lead.id),
                "email": lead.email,
                "first_name": lead.first_name,
                "last_name": lead.last_name,
                "company": lead.company,
                "conversion_probability": prob,
                "features": features,
                "model_type": artifact[
                    "model_type"
                ],
            }
        )

    db.commit()

    scored_leads.sort(
        key=lambda item: item[
            "conversion_probability"
        ],
        reverse=True,
    )

    for index, item in enumerate(
        scored_leads
    ):
        item["rank"] = index + 1

    return scored_leads


def score_leads_heuristic(
    db: Session,
    target_lead_ids: list,
) -> list:
    """
    Fallback scoring when model training is unavailable.
    """

    print(
        "Falling back to heuristic scoring algorithm..."
    )

    leads_to_score = (
        db.query(Lead)
        .filter(Lead.id.in_(target_lead_ids))
        .all()
    )

    scored_leads = []

    for lead in leads_to_score:
        interactions = (
            db.query(Interaction)
            .filter(Interaction.lead_id == lead.id)
            .all()
        )

        features = extract_features(
            lead,
            interactions,
        )

        score = 0.0

        if features["employee_count"] >= 500:
            score += 0.3

        elif features["employee_count"] >= 100:
            score += 0.2

        score += (
            features["avg_sentiment"] * 0.3
        )

        score += min(
            features["total_interactions"] * 0.05,
            0.2,
        )

        score += (
            features["inbound_ratio"] * 0.2
        )

        prob = max(
            min(score, 0.99),
            0.01,
        )

        lead.conversion_probability = prob

        scored_leads.append(
            {
                "lead_id": str(lead.id),
                "email": lead.email,
                "first_name": lead.first_name,
                "last_name": lead.last_name,
                "company": lead.company,
                "conversion_probability": prob,
                "features": features,
                "model_type": "heuristic",
            }
        )

    db.commit()

    scored_leads.sort(
        key=lambda item: item[
            "conversion_probability"
        ],
        reverse=True,
    )

    for index, item in enumerate(
        scored_leads
    ):
        item["rank"] = index + 1

    return scored_leads