# Doctor Appointment System + Waiting-Time Prediction

## Run
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py runserver

## Flow
User -> Register -> Login -> Dashboard -> **Predict waiting time** (Random Forest + XGBoost)
-> Book Appointment -> Booking History -> Find Doctors -> Treatments -> Feedback -> View Profile -> Logout

## Prediction module (`App/ml/`)
| File | Purpose |
|---|---|
| `transformers.py` | `IQRWinsorizer` (from your notebook) - must live in a module so the saved model can be loaded |
| `predictor.py` | feature prep, model loading, `predict_all()` |
| `data/hospital_waiting_time.csv` | your dataset |
| `artifacts/` | `xgboost_model.joblib`, `random_forest_model.joblib`, `model_profile.json` |

URLs: `/wait-time/`, `/wait-time/result/<id>/`, `/wait-time/history/`, `/model-performance/`

## Retraining
    python manage.py train_models
Re-creates both models with the same splits/seeds/hyper-parameters as `Hospital_Waiting_Time.ipynb`.
**Run this if you ever see "model could not be loaded"** - it means the scikit-learn/xgboost
versions on your machine differ from the ones used to create the saved files.

If you retrain inside the notebook, replace the notebook's `IQRWinsorizer` class with
`from App.ml.transformers import IQRWinsorizer`, otherwise the saved file can't be loaded by Django.

## Default admin login
Username: `admin`  Password: `Admin@123`  (created automatically by `migrate`; change it after first login,
or set `DEFAULT_ADMIN_USERNAME` / `DEFAULT_ADMIN_PASSWORD` / `DEFAULT_ADMIN_EMAIL` environment variables before migrating).
Forgot it? Run `python manage.py create_default_admin` to reset it.
