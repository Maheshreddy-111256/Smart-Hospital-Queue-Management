from django.db import models
from django.contrib.auth.hashers import make_password

# Create your models here.
class User(models.Model):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('doctor', 'Doctor'),
        ('patient', 'Patient'),
    )
    fullname = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=128)
    phone = models.CharField(max_length=15)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    is_active = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)
    
    # def save(self, *args, **kwargs):
    #     if not self.pk or 'password' in self.get_deferred_fields():
    #         self.password = make_password(self.password)
    #     super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.fullname} ({self.role})"
    
    class Meta:
        db_table = 'Users'


class PatientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    phone = models.CharField(max_length=15)
    address = models.TextField()
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=(('male', 'Male'), ('female', 'Female')), blank=True)

    def __str__(self):
        return f"Patient: {self.user.fullname}"
    
    class Meta:
        db_table = 'PatientProfile'


class DoctorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    specialization = models.CharField(max_length=100)
    experience = models.PositiveIntegerField()
    location = models.CharField(max_length=100)
    available_slots = models.TextField(help_text="Comma separated list of slots, e.g. 10:00,11:00")
    qualifications = models.CharField(max_length=255, blank=True)
    consultation_fee = models.DecimalField(max_digits=7, decimal_places=2, default=0.00)
    phone = models.CharField(max_length=15, blank=True)
    address = models.TextField(blank=True)
    available_days = models.CharField(max_length=100, blank=True, help_text="Comma-separated e.g. Monday,Tuesday")
    practice_name = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True, null=True)
    avatar = models.ImageField(upload_to='doctors/', null=True, blank=True)
    
    def __str__(self):
        return f"Dr. {self.user.fullname} - {self.specialization}"
    
    class Meta:
        db_table = 'DoctorProfile'


class Appointment(models.Model):
    STATUS_CHOICES = (
        ('booked', 'Booked'),
        ('cancelled', 'Cancelled'),
        ('completed', 'Completed')
    )
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='appointments')
    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='doctor_appointments')
    date = models.DateField()
    slot = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='booked')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Appointment: {self.patient.fullname} with Dr. {self.doctor.fullname} on {self.date} at {self.slot}"

    class Meta:
        db_table = 'Appointments'


class Treatment(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE)
    diagnosis = models.TextField()
    prescription = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    date_added = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Treatment for {self.appointment.patient.fullname} - {self.appointment.date}"

    class Meta:
        db_table = 'Treatment'

class Feedback(models.Model):
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='feedbacks')
    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_feedbacks')
    treatment = models.ForeignKey(Treatment, on_delete=models.CASCADE)
    message = models.TextField()
    rating = models.PositiveIntegerField(default=5)
    submitted_on = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Feedback by {self.patient.fullname} for Dr. {self.doctor.fullname}"

    class Meta:
        db_table = 'Feedback'


class WaitingTimePrediction(models.Model):
    """One saved waiting-time prediction made by a patient (powers the history list)."""
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wait_predictions')

    # Inputs (same fields as the training dataset)
    age = models.PositiveIntegerField()
    gender = models.CharField(max_length=10)
    patient_type = models.CharField(max_length=15)
    triage_level = models.PositiveSmallIntegerField()
    department = models.CharField(max_length=50)
    arrival_time = models.DateTimeField()
    queue_length = models.PositiveIntegerField()
    doctors_available = models.PositiveIntegerField()
    nurses_available = models.PositiveIntegerField()
    severity = models.PositiveSmallIntegerField()
    occupancy = models.PositiveSmallIntegerField()
    consultation_duration = models.PositiveIntegerField()
    previous_wait = models.PositiveIntegerField()

    # Outputs, in minutes (null if that model could not be loaded)
    xgboost_minutes = models.FloatField(null=True, blank=True)
    random_forest_minutes = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def best_minutes(self):
        """XGBoost is the better model on the test set; fall back to RF if it is missing."""
        return self.xgboost_minutes if self.xgboost_minutes is not None else self.random_forest_minutes

    def __str__(self):
        return f"{self.patient.fullname}: {self.best_minutes} min ({self.department})"

    class Meta:
        db_table = 'WaitingTimePrediction'
        ordering = ['-created_at']
