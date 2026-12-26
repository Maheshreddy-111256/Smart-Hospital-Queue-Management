"""Waiting-time prediction views (patient side) + model performance page.

Uses the same session-based login as the rest of the app (request.session['user_id']).
"""
from datetime import datetime

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from App.ml import predictor
from App.models import PatientProfile, User, WaitingTimePrediction


def _logged_in_user(request, role=None):
    """Return the logged-in User (optionally requiring a role) or None."""
    user_id = request.session.get('user_id')
    if not user_id:
        return None
    user = User.objects.filter(id=user_id).first()
    if user and role and user.role != role:
        return None
    return user


def _validate(post):
    """Validate the POSTed form. Returns (clean_values, errors_dict)."""
    clean, errors = {}, {}

    for key, (label, lo, hi, _default) in predictor.NUMERIC_FIELDS.items():
        raw = (post.get(key) or '').strip()
        try:
            value = int(raw)
        except ValueError:
            errors[key] = f"{label} must be a whole number."
            continue
        if not lo <= value <= hi:
            errors[key] = f"{label} must be between {lo} and {hi}."
        clean[key] = value

    for key, label, allowed in (
        ('gender', 'Gender', predictor.GENDERS),
        ('patient_type', 'Patient type', predictor.PATIENT_TYPES),
        ('department', 'Department', predictor.DEPARTMENTS),
    ):
        value = post.get(key, '')
        if value not in allowed:
            errors[key] = f"Please choose a valid {label.lower()}."
        clean[key] = value

    try:
        clean['arrival_time'] = datetime.strptime(post.get('arrival_time', ''), '%Y-%m-%dT%H:%M')
    except ValueError:
        errors['arrival_time'] = "Please enter a valid arrival date and time."

    return clean, errors


def _initial_values(user):
    """Defaults for a blank form: dataset medians, plus age/gender from the patient's profile."""
    values = {k: v[3] for k, v in predictor.NUMERIC_FIELDS.items()}
    values.update(gender='Male', patient_type='Outpatient', department='General Medicine',
                  arrival_time=timezone.localtime().strftime('%Y-%m-%dT%H:%M'))
    profile = PatientProfile.objects.filter(user=user).first()
    if profile:
        if profile.date_of_birth:
            today = timezone.localdate()
            dob = profile.date_of_birth
            values['age'] = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if profile.gender:
            values['gender'] = profile.gender.capitalize()
    return values


FIELD_HELP = {
    'age': 'Years',
    'triage_level': 'Scale 1-5 as recorded at triage',
    'severity': 'Scale 1-5 as assessed for the patient',
    'queue_length': 'People currently waiting',
    'doctors_available': 'Doctors on duty right now',
    'nurses_available': 'Nurses on duty right now',
    'occupancy': 'Percent of beds in use',
    'consultation_duration': 'Typical minutes per consultation',
    'previous_wait': 'Minutes the previous patient waited',
}
PATIENT_NUMERIC = ['age', 'triage_level', 'severity']
HOSPITAL_NUMERIC = ['queue_length', 'doctors_available', 'nurses_available',
                    'occupancy', 'consultation_duration', 'previous_wait']


def _form_context(values, errors=None):
    errors = errors or {}

    def build(keys):
        return [{
            'key': k, 'label': predictor.NUMERIC_FIELDS[k][0],
            'min': predictor.NUMERIC_FIELDS[k][1], 'max': predictor.NUMERIC_FIELDS[k][2],
            'help': FIELD_HELP[k], 'value': values.get(k, ''), 'error': errors.get(k),
        } for k in keys]

    return {
        'values': values,
        'errors': errors,
        'genders': predictor.GENDERS,
        'patient_types': predictor.PATIENT_TYPES,
        'departments': predictor.DEPARTMENTS,
        'patient_numeric': build(PATIENT_NUMERIC),
        'hospital_numeric': build(HOSPITAL_NUMERIC),
    }


# =============================  Predict Waiting Time  =============================
def predict_waiting_time(request):
    user = _logged_in_user(request, role='patient')
    if not user:
        messages.error(request, 'Please log in as a patient to predict waiting time.')
        return redirect('login')

    if request.method == 'POST':
        clean, errors = _validate(request.POST)
        if errors:
            return render(request, 'patient/predict_waiting_time.html',
                          _form_context(request.POST.dict(), errors))

        outcome = predictor.predict_all(clean)
        minutes = outcome['predictions']
        if minutes['xgboost'] is None and minutes['random_forest'] is None:
            messages.error(request, 'Prediction is unavailable right now. '
                                    + ' '.join(outcome['errors'].values()))
            return render(request, 'patient/predict_waiting_time.html',
                          _form_context(request.POST.dict()))

        record = WaitingTimePrediction.objects.create(
            patient=user,
            age=clean['age'], gender=clean['gender'], patient_type=clean['patient_type'],
            triage_level=clean['triage_level'], department=clean['department'],
            arrival_time=timezone.make_aware(clean['arrival_time']),
            queue_length=clean['queue_length'], doctors_available=clean['doctors_available'],
            nurses_available=clean['nurses_available'], severity=clean['severity'],
            occupancy=clean['occupancy'], consultation_duration=clean['consultation_duration'],
            previous_wait=clean['previous_wait'],
            xgboost_minutes=minutes['xgboost'], random_forest_minutes=minutes['random_forest'],
        )
        return redirect('prediction_result', prediction_id=record.id)

    return render(request, 'patient/predict_waiting_time.html', _form_context(_initial_values(user)))


# =============================  Prediction Result  =============================
def prediction_result(request, prediction_id):
    user = _logged_in_user(request, role='patient')
    if not user:
        return redirect('login')
    record = get_object_or_404(WaitingTimePrediction, id=prediction_id, patient=user)

    best = record.best_minutes
    label, colour = predictor.wait_band(best)
    profile = predictor.load_profile()
    return render(request, 'patient/prediction_result.html', {
        'p': record,
        'best_minutes': best,
        'best_model': 'XGBoost' if record.xgboost_minutes is not None else 'Random Forest',
        'band_label': label,
        'band_colour': colour,
        'within5': profile.get('models', {}).get('xgboost', {}).get('test', {}).get('Within5'),
        'difference': (abs(record.xgboost_minutes - record.random_forest_minutes)
                       if record.xgboost_minutes is not None and record.random_forest_minutes is not None
                       else None),
    })


# =============================  Prediction History  =============================
def prediction_history(request):
    user = _logged_in_user(request, role='patient')
    if not user:
        return redirect('login')
    return render(request, 'patient/prediction_history.html',
                  {'predictions': WaitingTimePrediction.objects.filter(patient=user)})


# =============================  Model Performance  =============================
def model_performance(request):
    user = _logged_in_user(request)
    if not user:
        return redirect('login')

    profile = predictor.load_profile()
    models = []
    for key, info in profile.get('models', {}).items():
        top = list(info['importance'].items())[:8]
        models.append({
            'key': key, 'label': info['label'], 'test': info['test'],
            'validation': info['validation'], 'top_features': top,
            'is_best': key == profile.get('best_model'),
            'max_importance': top[0][1] if top else 1,
        })
    models.sort(key=lambda m: m['test']['MAE'])
    return render(request, 'patient/model_performance.html', {'profile': profile, 'models': models})
