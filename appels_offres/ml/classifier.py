
"""
Classification automatique du secteur des appels d'offres.
Pipeline : TF-IDF + SVM linéaire calibré.
"""

import logging
import os
import pickle
import tempfile

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.pipeline import Pipeline


logger = logging.getLogger(__name__)

MODEL_PATH = os.path.join(os.path.dirname(__file__), "secteur_model.pkl")

# Cache du modèle chargé en mémoire
_MODEL_CACHE = None
_MODEL_MTIME = None


def build_pipeline():
    """Construit le pipeline TF-IDF + SVM calibré."""

    base_svm = LinearSVC(C=1.0, max_iter=2000)
    calibrated = CalibratedClassifierCV(base_svm, cv=3)

    return Pipeline([
        ("tfidf", TfidfVectorizer(
            lowercase=True,
            stop_words=None,
            ngram_range=(1, 3),
            min_df=2,
            max_df=0.9,
        )),
        ("clf", calibrated),
    ])


def train_and_save(textes, labels):
    """Entraîne et sauvegarde le modèle de manière sécurisée."""

    global _MODEL_CACHE, _MODEL_MTIME

    if not textes or not labels or len(textes) != len(labels):
        raise ValueError("Les textes et les labels sont invalides.")

    if len(set(labels)) < 2:
        raise ValueError("Au moins deux secteurs sont nécessaires.")

    pipeline = build_pipeline()
    pipeline.fit(textes, labels)

    # Préparer le fichier temporaire dans le même répertoire.
    repertoire = os.path.dirname(MODEL_PATH)

    fd, chemin_temporaire = tempfile.mkstemp(
        prefix="secteur_model_",
        suffix=".tmp",
        dir=repertoire,
    )

    try:
        with os.fdopen(fd, "wb") as fichier:
            pickle.dump(pipeline, fichier)
            fichier.flush()
            os.fsync(fichier.fileno())

        # Remplacement atomique de l'ancien modèle.
        os.replace(chemin_temporaire, MODEL_PATH)

    except Exception:
        if os.path.exists(chemin_temporaire):
            os.remove(chemin_temporaire)
        raise

    _MODEL_CACHE = pipeline
    _MODEL_MTIME = os.path.getmtime(MODEL_PATH)

    return pipeline


def load_model():
    """Charge le modèle et le conserve en mémoire."""

    global _MODEL_CACHE, _MODEL_MTIME

    if not os.path.exists(MODEL_PATH):
        _MODEL_CACHE = None
        _MODEL_MTIME = None
        return None

    try:
        modification = os.path.getmtime(MODEL_PATH)

        if (
            _MODEL_CACHE is not None
            and _MODEL_MTIME == modification
        ):
            return _MODEL_CACHE

        with open(MODEL_PATH, "rb") as fichier:
            modele = pickle.load(fichier)

        _MODEL_CACHE = modele
        _MODEL_MTIME = modification

        return modele

    except Exception:
        logger.exception("Impossible de charger le modèle IA.")
        return None


def predict_secteur(texte):
    """
    Prédit le secteur d'un appel d'offres.

    Retourne (secteur_predit, confiance).
    En cas d'erreur : (None, 0.0).
    """

    if not isinstance(texte, str) or not texte.strip():
        return None, 0.0

    model = load_model()

    if model is None:
        return None, 0.0

    try:
        prediction = model.predict([texte])[0]
        probabilites = model.predict_proba([texte])[0]
        confiance = float(max(probabilites))

        return prediction, confiance

    except Exception:
        logger.exception("Erreur pendant la classification IA.")
        return None, 0.0
