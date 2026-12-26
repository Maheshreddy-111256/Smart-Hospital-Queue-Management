from django.urls import path
from . import views, prediction_views

urlpatterns = [
    path('', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    
    #=======================  admin urls  ========================================
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-manage-doctors/', views.manage_doctors, name='manage_doctors'),
    path('admin-add-doctor/', views.add_doctor, name='add_doctor'),
    path('admin-edit-doctor/<int:doctor_id>/', views.edit_doctor, name='edit_doctor'),
    path('admin-delete-doctor/<int:doctor_id>/', views.delete_doctor, name='delete_doctor'),
    path('admin-view-doctor/<int:doctor_id>/', views.view_doctor, name='view_doctor'),
    path('doctor/<int:doctor_id>/schedule/', views.view_schedule, name='view_schedule'),
    path('admin-view-patients/', views.admin_view_patients, name='admin_view_patients'),
    path('admin-patient/<int:patient_id>/', views.admin_patient_detail, name='admin_patient_detail'),
    path('admin-view-appointments/', views.admin_view_appointments, name='admin_view_appointments'),
    path('admin-view-feedbacks/', views.admin_view_feedbacks, name='admin_view_feedbacks'),
    
    #=============================   doctor urls   ==========================================
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor/appointment/<int:appointment_id>/', views.doctor_appointment_detail, name='doctor_appointment_detail'),
    path('doctor/view-appointments/', views.doctor_appointments, name='doctor_appointments'),
    path('doctor/patient/<int:patient_id>/history/', views.view_patient_history, name='view_patient_history'),
    path('doctor/appointment/<int:appointment_id>/add-treatment/', views.add_treatment, name='add_treatment'),
    path('doctor/view-patients/', views.doctor_view_patients, name='doctor_view_patients'),
    path('doctor/view-patient/<int:patient_id>/', views.doctor_patient_detail, name='doctor_patient_detail'),
    
    #======================================   patient   ======================================
    path('patient/dashboard/', views.patient_dashboard, name='patient_dashboard'),
    path('appointment/<int:appointment_id>/', views.appointment_detail, name='appointment_detail'),
    path('new-booking/', views.new_booking, name='new_booking'),
    path('booking-history/', views.booking_history, name='booking_history'),
    path('cancel-booking/<int:appointment_id>/', views.cancel_booking, name='cancel_booking'),
    path('search-doctors/', views.search_doctors, name='search_doctors'),
    path('doctor/<int:doctor_id>/', views.view_doctor_profile, name='doctor_profile'),
    path('book/<int:doctor_id>/', views.book_doctor, name='book_doctor'),
    path('treatments/', views.patient_treatments, name='patient_treatments'),
    path('treatment/<int:treatment_id>/', views.treatment_detail, name='treatment_detail'),
    path('feedbacks/', views.patient_feedbacks, name='patient_feedbacks'),
    path('feedbacks/submit/<int:treatment_id>/', views.submit_feedback, name='submit_feedback'),
    
    #==================================   waiting-time prediction   ==================================
    path('wait-time/', prediction_views.predict_waiting_time, name='predict_waiting_time'),
    path('wait-time/result/<int:prediction_id>/', prediction_views.prediction_result, name='prediction_result'),
    path('wait-time/history/', prediction_views.prediction_history, name='prediction_history'),
    path('model-performance/', prediction_views.model_performance, name='model_performance'),
    
    
    #======================================   Profile   ======================================
    path('profile/', views.view_profile, name='view_profile'),
    path('profile/update/', views.update_profile, name='update_profile'),
    path('change-password/', views.change_password, name='change_password'),
    path('doctor/schedule/', views.manage_schedule, name='manage_schedule'),
]