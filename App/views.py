from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.utils.crypto import constant_time_compare
from App.models import User, PatientProfile, DoctorProfile, Appointment, Feedback, Treatment, WaitingTimePrediction

# username: admin  password: Admin@123
def verify_password(user, raw_password):
    """Check a password against the stored value.

    Passwords are stored hashed. Older rows that still hold plain text are accepted once
    and upgraded to a hash immediately, so existing accounts keep working.
    """
    if check_password(raw_password, user.password):
        return True
    if constant_time_compare(user.password, raw_password):  # legacy plain-text row
        user.password = make_password(raw_password)
        user.save(update_fields=['password'])
        return True
    return False


# ===================================  Register View   ====================================
def register_view(request):
    if request.method == 'POST':
        fullname = request.POST.get('fullname')
        email = request.POST.get('email')
        password = request.POST.get('password')
        phone = request.POST.get('phone')
        role = 'patient'  # public sign-up is patient-only; doctors are added by the admin
        
        if User.objects.filter(fullname=fullname).exists():
            messages.error(request, 'Username already exists')
        elif User.objects.filter(email=email).exists():
            messages.error(request, 'Email already registered')
        else:
            user = User.objects.create(
                fullname=fullname,
                email=email,
                password=make_password(password),
                phone = phone,
                role=role,
                is_verified=True
            )
            PatientProfile.objects.create(user=user, phone=phone)
            messages.success(request, 'Registered successfully')
            return redirect('login')

    return render(request, 'registration/register.html')


#=============================   Login View   =====================================
def login_view(request):
    if request.method == 'POST':
        fullname = request.POST['fullname']
        password = request.POST['password']
        user = next((u for u in User.objects.filter(fullname=fullname, is_active=True)
                     if verify_password(u, password)), None)
        if user is not None:
            request.session['user_id'] = user.id
            request.session['user_role'] = user.role
            request.session['user_name'] = user.fullname
            if user.role == 'admin':
                return redirect('admin_dashboard')
            elif user.role == 'doctor':
                return redirect('doctor_dashboard')
            else:
                return redirect('patient_dashboard')
        else:
            messages.error(request, 'Invalid username or password')

    return render(request, 'registration/login.html')


#================================   Logout View  =====================================
def logout_view(request):
    request.session.flush()
    return redirect('login')



#==================================  Admin panel ======================================
#===============================  Admin Dashboard =====================================
def admin_dashboard(request):
    if request.session.get('user_role') != 'admin':
        return redirect('login')
    users = User.objects.all()
    appointments = Appointment.objects.all()
    feedbacks = Feedback.objects.all()
    return render(request, 'admin/admin_dashboard.html', {
        'users': users,
        'appointments': appointments,
        'feedbacks': feedbacks
    })
    

#===============================  Manage Doctors =====================================
from django.db.models import Count, Avg
from datetime import date
from django.db.models import Q
from datetime import timedelta


def is_doctor_available_today(doctor):
    today_day = date.today().strftime('%A')
    if not doctor.available_days:
        return False
    days = [d.strip() for d in doctor.available_days.split(',')]
    return today_day in days

def manage_doctors(request):
    doctors = DoctorProfile.objects.select_related('user').filter(user__role='doctor')

    # GET params
    query = request.GET.get('search', '').strip()
    specialization = request.GET.get('specialization')
    availability = request.GET.get('availability')
    available_day = request.GET.get('available_day')
    min_exp = request.GET.get('min_experience')
    max_exp = request.GET.get('max_experience')
    sort = request.GET.get('sort')

    # Search filter
    if query:
        doctors = doctors.filter(
            Q(user__fullname__icontains=query) |
            Q(specialization__icontains=query) |
            Q(user__email__icontains=query)
        )

    # Specialization filter
    if specialization:
        doctors = doctors.filter(specialization=specialization)

    # Experience filter
    if min_exp:
        doctors = doctors.filter(experience__gte=min_exp)
    if max_exp:
        doctors = doctors.filter(experience__lte=max_exp)

    today = date.today()

    # Availability filter fix
    if availability == 'today':
        today_day = today.strftime('%A')
        regex_pattern = rf'(^|,\s*){today_day}(\s*,|$)'
        doctors = doctors.filter(available_days__iregex=regex_pattern)

    elif availability == 'week':
        end_date = today + timedelta(days=7)
        # Filter doctors available on any day in next 7 days (you can improve this if needed)
        # For simplicity, not implementing here - can be skipped or custom logic added later

    # Specific available day filter
    if available_day:
        regex_pattern = rf'(^|,\s*){available_day}(\s*,|$)'
        doctors = doctors.filter(available_days__iregex=regex_pattern)

    # Sorting
    if sort == 'name_asc':
        doctors = doctors.order_by('user__fullname')
    elif sort == 'name_desc':
        doctors = doctors.order_by('-user__fullname')
    elif sort == 'experience_asc':
        doctors = doctors.order_by('experience')
    elif sort == 'experience_desc':
        doctors = doctors.order_by('-experience')

    # Add extra data and availability check
    for doc in doctors:
        doc.appointment_count = Appointment.objects.filter(doctor=doc.user).count()
        feedbacks = Feedback.objects.filter(doctor=doc.user)
        doc.rating = round(feedbacks.aggregate(avg_rating=Avg('rating'))['avg_rating'] or 0)
        doc.latest_feedback = feedbacks.order_by('-submitted_on').first()
        doc.is_available_today = is_doctor_available_today(doc)

    # Overall stats
    total_doctors = DoctorProfile.objects.filter(user__role='doctor').count()
    available_today = 0
    for d in DoctorProfile.objects.filter(user__role='doctor'):
        if is_doctor_available_today(d):
            available_today += 1
    avg_experience = DoctorProfile.objects.filter(user__role='doctor').aggregate(avg=Avg('experience'))['avg'] or 0
    specialization_counts = DoctorProfile.objects.values('specialization').annotate(count=Count('id')).order_by('-count')
    top_specialization = specialization_counts[0]['specialization'] if specialization_counts else 'N/A'
    specializations = DoctorProfile.objects.values_list('specialization', flat=True).distinct()

    context = {
        'doctors': doctors,
        'search_query': query,
        'specializations': specializations,
        'selected_specialization': specialization,
        'min_experience': min_exp,
        'max_experience': max_exp,
        'availability': availability,
        'available_day': available_day,
        'sort': sort,
        'total_doctors': total_doctors,
        'available_today': available_today,
        'avg_experience': round(avg_experience, 1),
        'top_specialization': top_specialization,
    }
    return render(request, 'admin/manage_doctors.html', context)


#===============================  Add Doctors =====================================
from django.contrib.auth.hashers import make_password
def add_doctor(request):
    if request.method == 'POST':
        fullname = request.POST.get('fullname')
        email = request.POST.get('email')
        password = request.POST.get('password')
        specialization = request.POST.get('specialization')
        experience = request.POST.get('experience')
        location = request.POST.get('location')
        slots = request.POST.get('available_slots')
        qualifications = request.POST.get('qualifications')
        consultation_fee = request.POST.get('consultation_fee')
        phone = request.POST.get('phone')
        address = request.POST.get('address')
        practice_name = request.POST.get('practice_name')
        bio = request.POST.get('bio')

        # ✅ Get available days (multiple select)
        available_days_list = request.POST.getlist('available_days')
        available_days = ",".join(available_days_list)  # store as comma-separated

        # Optional avatar
        avatar = request.FILES.get('avatar')

        if User.objects.filter(email=email).exists():
            messages.error(request, 'Email already exists.')
            return redirect('add_doctor')

        # Create user
        user = User.objects.create(
            fullname=fullname,
            email=email,
            password=make_password(password),
            role='doctor',
            is_active=True,
            is_verified=True
        )

        # Create doctor profile
        DoctorProfile.objects.create(
            user=user,
            specialization=specialization,
            experience=experience,
            location=location,
            available_slots=slots,
            qualifications=qualifications,
            consultation_fee=consultation_fee,
            phone=phone,
            address=address,
            available_days=available_days,  # ✅ Saving days here
            practice_name=practice_name,
            bio=bio,
            avatar=avatar
        )

        messages.success(request, 'Doctor added successfully.')
        return redirect('manage_doctors')

    return render(request, 'admin/add_doctor.html')



#===============================  View Doctors =====================================
def view_doctor(request, doctor_id):
    doctor = DoctorProfile.objects.select_related('user').get(id=doctor_id)
    feedbacks = doctor.user.received_feedbacks.all()

    total_feedbacks = feedbacks.count()
    rating_percentages = {}
    if total_feedbacks > 0:
        for star in range(1, 6):
            count = feedbacks.filter(rating=star).count()
            rating_percentages[star] = round(count * 100 / total_feedbacks, 1)
    else:
        rating_percentages = {star: 0 for star in range(1, 6)}

    # Prepare rating (average)
    avg_rating = round(feedbacks.aggregate(avg_rating=Avg('rating'))['avg_rating'] or 0, 1)

    context = {
        'doctor': doctor,
        'rating_percentages': rating_percentages,
        'doctor.rating': avg_rating,  # you may want to add this attribute or just use avg_rating directly
        'doctor.latest_feedback': feedbacks.order_by('-submitted_on').first(),
    }
    return render(request, 'admin/view_doctor.html', context)


#===============================  View Schedules =====================================
def view_schedule(request, doctor_id):
    doctor = get_object_or_404(DoctorProfile, id=doctor_id)

    # Split available days and slots into lists
    available_days = [day.strip() for day in doctor.available_days.split(',')] if doctor.available_days else []
    available_slots = [slot.strip() for slot in doctor.available_slots.split(',')] if doctor.available_slots else []

    context = {
        'doctor': doctor,
        'available_days': available_days,
        'available_slots': available_slots,
    }
    return render(request, 'admin/view_schedule.html', context)


#===============================  Edit Doctors =====================================
def edit_doctor(request, doctor_id):
    doctor = get_object_or_404(DoctorProfile, id=doctor_id)
    if request.method == 'POST':
        user = doctor.user
        user.fullname = request.POST.get('fullname')
        user.email = request.POST.get('email')
        user.save()

        doctor.specialization = request.POST.get('specialization')
        doctor.experience = request.POST.get('experience')
        doctor.location = request.POST.get('location')
        doctor.available_slots = request.POST.get('available_slots')
        doctor.qualifications = request.POST.get('qualifications')
        doctor.consultation_fee = request.POST.get('consultation_fee')
        doctor.save()

        messages.success(request, 'Doctor updated successfully.')
        return redirect('manage_doctors')

    return render(request, 'admin/edit_doctor.html', {'doctor': doctor})


#===============================  Delete Doctors =====================================
def delete_doctor(request, doctor_id):
    doctor = get_object_or_404(DoctorProfile, id=doctor_id)
    user = doctor.user
    doctor.delete()
    user.delete()
    messages.success(request, 'Doctor deleted successfully.')
    return redirect('manage_doctors')


#===============================  Admin View Patients =====================================
def admin_view_patients(request):
    query = request.GET.get('q', '')
    patients = User.objects.filter(role='patient')

    if query:
        patients = patients.filter(fullname__icontains=query) | patients.filter(id__icontains=query)

    return render(request, 'admin/view_patients.html', {'patients': patients, 'query': query})


#===============================  Admin Patient Details =====================================
def admin_patient_detail(request, patient_id):
    patient = get_object_or_404(User, id=patient_id, role='patient')
    treatments = Treatment.objects.filter(appointment__patient=patient).select_related('appointment__doctor')
    return render(request, 'admin/patient_detail.html', {
        'patient': patient,
        'treatments': treatments
    })


#===============================  Admin View Appointments =====================================
def admin_view_appointments(request):
    if request.session.get('user_role') != 'admin':
        return redirect('login')

    date_filter = request.GET.get('date')

    if date_filter:
        try:
            selected_date = datetime.strptime(date_filter, "%Y-%m-%d").date()
            appointments = Appointment.objects.select_related('patient', 'doctor').filter(date=selected_date)
        except ValueError:
            appointments = Appointment.objects.select_related('patient', 'doctor').all()
            selected_date = None
    else:
        appointments = Appointment.objects.select_related('patient', 'doctor').all()
        selected_date = None

    return render(request, 'admin/admin_view_appointments.html', {
        'appointments': appointments,
        'date_filter': date_filter,
        'selected_date': selected_date,
    })


#===============================  Admin View feedbacks =====================================
from django.db.models import Q
def admin_view_feedbacks(request):
    query = request.GET.get('q', '')
    feedbacks = Feedback.objects.all()

    if query:
        feedbacks = feedbacks.filter(
            Q(patient__fullname__icontains=query)
        )

    return render(request, 'admin/view_feedbacks.html', {
        'feedbacks': feedbacks,
        'query': query
    })


#=====================================  Doctor panel  ====================================
#===============================  Doctor Dashboard =====================================
def doctor_dashboard(request):
    if request.session.get('user_role') != 'doctor':
        messages.error(request, "Unauthorized access.")
        return redirect('login')

    doctor_id = request.session.get('user_id')
    doctor_user = User.objects.get(id=doctor_id)

    # Fetch appointments
    appointments = Appointment.objects.filter(
        doctor=doctor_user
    ).order_by('-date', '-created_at')

    # Stats
    total_appointments = appointments.count()
    total_treatments = appointments.filter(status='completed').count()

    context = {
        'appointments': appointments,
        'doctor': doctor_user,
        'total_appointments': total_appointments,
        'total_treatments': total_treatments,
    }
    return render(request, 'doctor/doctor_dashboard.html', context)


#===============================  doctor_appointment_details =====================================
def doctor_appointment_detail(request, appointment_id):
    # Ensure doctor is logged in
    doctor_user = request.session.get('user_id')
    doctor = get_object_or_404(User, id=doctor_user, role='doctor')

    appointment = get_object_or_404(Appointment, id=appointment_id, doctor=doctor)

    context = {
        'appointment': appointment,
        'patient': appointment.patient,
    }
    return render(request, 'doctor/doctor_appointment_view.html', context)


#===============================  Doctor Appointments =====================================
def doctor_appointments(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')

    try:
        doctor_profile = DoctorProfile.objects.get(user_id=user_id)
    except DoctorProfile.DoesNotExist:
        return redirect('login')

    appointments = Appointment.objects.filter(doctor_id=user_id).select_related('patient')

    # Annotate whether each appointment has treatment
    for appt in appointments:
        appt.has_treatment = Treatment.objects.filter(appointment=appt).exists()

    date_filter = request.GET.get('date')
    if date_filter:
        appointments = appointments.filter(date=date_filter)

    return render(request, 'doctor/view_appointments.html', {
        'appointments': appointments,
        'doctor': doctor_profile,
        'date_filter': date_filter,
    })


#===============================  View Patient History =====================================
def view_patient_history(request, patient_id):
    if request.session.get('user_role') != 'doctor':
        return redirect('login')

    patient = get_object_or_404(User, id=patient_id, role='patient')
    treatments = Treatment.objects.filter(appointment__patient=patient).order_by('-date_added')

    return render(request, 'doctor/patient_history.html', {
        'patient': patient,
        'treatments': treatments
    })  


#===============================  Add Treatment =====================================
def add_treatment(request, appointment_id):
    if request.session.get('user_role') != 'doctor':
        return redirect('login')

    appointment = get_object_or_404(Appointment, id=appointment_id)

    if request.method == 'POST':
        diagnosis = request.POST.get('diagnosis')
        prescription = request.POST.get('prescription')
        notes = request.POST.get('notes')

        Treatment.objects.create(
            appointment=appointment,
            diagnosis=diagnosis,
            prescription=prescription,
            notes=notes
        )
        appointment.status = 'completed'
        appointment.save()

        return redirect('doctor_appointments')

    return render(request, 'doctor/add_treatment.html', {'appointment': appointment})


#===============================  Doctor View Patients =====================================
from django.db.models import Q
def doctor_view_patients(request):
    doctor_id = request.session.get('user_id')

    # You can add filtering if needed (e.g., only patients with appointments with this doctor)
    query = request.GET.get('q', '')
    patients = User.objects.filter(role='patient')

    if query:
        patients = patients.filter(fullname__icontains=query)

    return render(request, 'doctor/view_patients.html', {
        'patients': patients,
        'query': query
    })


#===============================  Doctor Patient Details =====================================
def doctor_patient_detail(request, patient_id):
    # Get the user object with role='patient'
    patient_user = get_object_or_404(User, id=patient_id, role='patient')

    # Get the profile using the user object
    patient_profile = get_object_or_404(PatientProfile, user=patient_user)

    # Get the patient's appointments
    appointments = Appointment.objects.filter(patient=patient_user)

    # Get treatments for the patient's appointments
    treatments = Treatment.objects.filter(appointment__in=appointments).select_related('appointment')

    return render(request, 'doctor/patient_detail.html', {
        'patient': patient_user,
        'profile': patient_profile,
        'appointments': appointments,
        'treatments': treatments,
    })


#===============================  Patient Panel =====================================
#===================================  Patient Dashboard  ============================
def patient_dashboard(request):
    user_id = request.session.get('user_id')
    if not user_id:
        messages.error(request, 'Please log in first.')
        return redirect('login')

    try:
        patient = User.objects.get(id=user_id)
    except User.DoesNotExist:
        messages.error(request, 'Patient not found.')
        return redirect('login')

    # Fetch data
    appointments = Appointment.objects.filter(patient=patient).order_by('-date', '-created_at')
    treatments = Treatment.objects.filter(appointment__patient=patient).order_by('-date_added')

    upcoming_appointments = appointments.filter(status='booked').count()
    completed_appointments = appointments.filter(status='completed').count()
    treatments_count = treatments.count()

    context = {
        'recent_predictions': WaitingTimePrediction.objects.filter(patient=patient)[:3],
        'appointments': appointments,
        'treatments': treatments,
        'upcoming_appointments': upcoming_appointments,
        'completed_appointments': completed_appointments,
        'treatments_count': treatments_count,
        'request': request  # Needed for `request.session.user_name` in template
    }

    return render(request, 'patient/patient_dashboard.html', context)


#===============================  Appointment Details =====================================
def appointment_detail(request, appointment_id):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')
    try:
        appointment = Appointment.objects.get(id=appointment_id, patient_id=user_id)
    except Appointment.DoesNotExist:
        messages.error(request, "Appointment not found.")
        return redirect('patient_dashboard')

    context = {
        'appointment': appointment
    }
    return render(request, 'patient/appointment_detail.html', context)


#===============================  New Booking =====================================
def new_booking(request):
    user_id = request.session.get('user_id')
    if not user_id:
        messages.error(request, 'Please log in to book an appointment.')
        return redirect('login')

    user = get_object_or_404(User, pk=user_id)

    if user.role != 'patient':
        messages.error(request, 'Access denied.')
        return redirect('login')

    doctors = DoctorProfile.objects.select_related('user').all()
    slots = ['10:00 AM', '11:00 AM', '12:00 PM', '2:00 PM', '3:00 PM', '4:00 PM']

    if request.method == 'POST':
        doctor_id = request.POST.get('doctor')
        date_str = request.POST.get('date')
        slot = request.POST.get('slot')

        if not doctor_id or not date_str or not slot:
            messages.error(request, 'All fields are required.')
            return redirect('new_booking')

        booking_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        doctor = DoctorProfile.objects.get(id=doctor_id)

        exists = Appointment.objects.filter(
            doctor=doctor.user,
            date=booking_date,
            slot=slot
        ).exclude(status='cancelled').exists()

        if exists:
            messages.warning(request, f"{doctor.user.fullname} is not available on {booking_date} at {slot}")
        else:
            Appointment.objects.create(
                patient=user,
                doctor=doctor.user,
                date=booking_date,
                slot=slot,
                status='booked'
            )
            messages.success(request, 'Appointment booked successfully!')
            return redirect('booking_history')

    context = {
        'doctors': doctors,
        'slots': slots,
        'today': date.today().isoformat(),
    }
    return render(request, 'patient/book_appointment.html', context)


#===============================  Booking History =====================================
def booking_history(request):
    user_id = request.session.get('user_id')
    if not user_id:
        messages.error(request, 'Please log in first.')
        return redirect('login')

    user = get_object_or_404(User, pk=user_id)

    if user.role != 'patient':
        messages.error(request, 'Access denied.')
        return redirect('login')

    bookings = Appointment.objects.filter(patient=user).order_by('-date')

    context = {
        'bookings': bookings
    }
    return render(request, 'patient/booking_history.html', context)


#===============================  Cancel Booking =====================================
def cancel_booking(request, appointment_id):
    user_id = request.session.get('user_id')
    if not user_id:
        messages.error(request, 'Please log in first.')
        return redirect('login')

    appointment = get_object_or_404(Appointment, id=appointment_id, patient_id=user_id)

    if appointment.status != 'booked':
        messages.warning(request, 'Only booked appointments can be cancelled.')
    else:
        appointment.status = 'cancelled'
        appointment.save()
        messages.success(request, 'Appointment cancelled successfully.')

    return redirect('booking_history')


#===============================  Search Doctors =====================================
def search_doctors(request):
    query = request.GET.get('q', '')
    specialization = request.GET.get('specialization', '')
    min_experience = request.GET.get('experience', '')
    max_fee = request.GET.get('fee', '')

    doctors = DoctorProfile.objects.select_related('user').filter(user__role='doctor')

    if query:
        doctors = doctors.filter(
            user__fullname__icontains=query
        ) | doctors.filter(
            specialization__icontains=query
        ) | doctors.filter(
            location__icontains=query
        )

    if specialization:
        doctors = doctors.filter(specialization__icontains=specialization)

    if min_experience:
        doctors = doctors.filter(experience__gte=int(min_experience))

    if max_fee:
        doctors = doctors.filter(consultation_fee__lte=int(max_fee))

    # Collect unique specializations for filter dropdown
    specializations = DoctorProfile.objects.values_list('specialization', flat=True).distinct()

    context = {
        'doctors': doctors,
        'query': query,
        'specializations': specializations,
        'selected_specialization': specialization,
        'min_experience': min_experience,
        'max_fee': max_fee,
    }
    return render(request, 'patient/search_doctors.html', context)


#===============================  View Doctor Profile =====================================
def view_doctor_profile(request, doctor_id):
    doctor = get_object_or_404(DoctorProfile, id=doctor_id)
    return render(request, 'doctor/doctor_profile.html', {'doctor': doctor})


#===============================  Book Doctor =====================================
from datetime import date, datetime
def book_doctor(request, doctor_id):
    doctor = get_object_or_404(DoctorProfile, id=doctor_id)
    today = date.today()

    if request.method == 'POST':
        selected_date = request.POST.get('date')
        slot = request.POST.get('slot')
        user_id = request.session.get('user_id')
        if not user_id:
            messages.error(request, 'Please log in to book an appointment.')
            return redirect('login')
        if selected_date and slot:
            patient = get_object_or_404(User, id=user_id)
            if Appointment.objects.filter(doctor=doctor.user, date=selected_date, slot=slot).exclude(status='cancelled').exists():
                messages.warning(request, f"Dr. {doctor.user.fullname} is already booked on {selected_date} at {slot}. Please pick another slot.")
                return redirect(f"{request.path}?date={selected_date}")
            Appointment.objects.create(
                patient=patient,
                doctor=doctor.user,
                date=selected_date,
                slot=slot
            )
            messages.success(request, 'Appointment booked successfully.')
            return redirect('booking_history')

    selected_date = request.GET.get('date')
    all_slots = doctor.available_slots.split(",")
    slots = []

    # Filter slots based on time if today
    if selected_date:
        selected_date_obj = datetime.strptime(selected_date, '%Y-%m-%d').date()
        current_time = datetime.now().time()

        for slot in all_slots:
            slot_time = datetime.strptime(slot.strip(), '%I:%M').time()
            if selected_date_obj > today or (selected_date_obj == today and slot_time > current_time):
                slots.append(slot.strip())

    context = {
        'doctor': doctor,
        'selected_date': selected_date,
        'slots': slots,
        'today': today,  # 🔥🔥 important line
    }
    return render(request, 'doctor/book_doctor.html', context)


#===============================  Patient Treatments =====================================
def patient_treatments(request):
    if request.session.get('user_role') != 'patient':
        return redirect('login')

    user_id = request.session.get('user_id')

    treatments = Treatment.objects.filter(appointment__patient_id=user_id).order_by('-date_added')
    return render(request, 'patient/patient_treatments.html', {'treatments': treatments})


#================================  Treatment Details  ================================
def treatment_detail(request, treatment_id):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')
    treatment = get_object_or_404(Treatment, id=treatment_id, appointment__patient_id=user_id)

    return render(request, 'patient/treatment_detail.html', {
        'treatment': treatment
    })
    
    
#===============================  Patient Feedback =====================================
def patient_feedbacks(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')

    patient = get_object_or_404(User, id=user_id, role='patient')
    
    feedbacks = Feedback.objects.filter(patient=patient).select_related('doctor', 'treatment')

    # All treatments for this patient that have not been reviewed yet
    reviewed_treatment_ids = feedbacks.values_list('treatment_id', flat=True)
    treatments = Treatment.objects.filter(appointment__patient=patient).exclude(id__in=reviewed_treatment_ids)

    return render(request, 'patient/feedbacks.html', {
        'feedbacks': feedbacks,
        'treatments': treatments
    })


#===============================  Submit Feedback =====================================
def submit_feedback(request, treatment_id):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')

    patient = get_object_or_404(User, id=user_id, role='patient')
    treatment = get_object_or_404(Treatment, id=treatment_id, appointment__patient=patient)
    doctor = treatment.appointment.doctor

    if request.method == 'POST':
        message = request.POST.get('message')
        rating = request.POST.get('rating')

        if not (rating or '').isdigit() or not 1 <= int(rating) <= 5:
            messages.error(request, "Please choose a rating between 1 and 5.")
            return redirect('patient_feedbacks')
        if Feedback.objects.filter(patient=patient, treatment=treatment).exists():
            messages.warning(request, "You have already given feedback for this treatment.")
            return redirect('patient_feedbacks')

        Feedback.objects.create(
            patient=patient,
            doctor=doctor,
            treatment=treatment,
            message=message,
            rating=rating
        )
        messages.success(request, "Feedback submitted successfully.")
    return redirect('patient_feedbacks')



#======================================   Profile for all panels   ======================================
#======================================   View Profile   ======================================
def view_profile(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')  # Redirect if not logged in

    user = get_object_or_404(User, id=user_id)
    
    # Fetch role-specific profile if needed
    profile = None
    if user.role == 'doctor':
        profile = DoctorProfile.objects.filter(user=user).first()
    elif user.role == 'patient':
        profile = PatientProfile.objects.filter(user=user).first()

    return render(request, 'profile/view_profile.html', {
        'user': user,
        'profile': profile
    })


#======================================   Update Profile   ======================================
def update_profile(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')

    user = get_object_or_404(User, id=user_id)

    # Get the related profile based on role
    profile = None
    if user.role == 'patient':
        profile = get_object_or_404(PatientProfile, user=user)
    elif user.role == 'doctor':
        profile = get_object_or_404(DoctorProfile, user=user)

    if request.method == 'POST':
        # Update common fields
        user.fullname = request.POST.get('fullname')
        user.phone = request.POST.get('phone')
        user.email = request.POST.get('email')
        user.save()

        # Update patient-specific fields
        if user.role == 'patient':
            profile.address = request.POST.get('address')
            profile.gender = request.POST.get('gender')
            profile.date_of_birth = request.POST.get('dob') or None
            profile.save()

        # Update doctor-specific fields
        elif user.role == 'doctor':
            profile.specialization = request.POST.get('specialization')
            profile.location = request.POST.get('location')
            profile.consultation_fee = request.POST.get('fee') or None
            profile.save()

        return redirect('view_profile')

    return render(request, 'profile/update_profile.html', {
        'user': user,
        'profile': profile
    })


#======================================   Change password   ======================================
def change_password(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')

    user = get_object_or_404(User, id=user_id)

    if request.method == 'POST':
        current = request.POST.get('current_password')
        new = request.POST.get('new_password')
        confirm = request.POST.get('confirm_password')

        if not verify_password(user, current):
            messages.error(request, "Current password is incorrect.")
        elif new != confirm:
            messages.error(request, "New passwords do not match.")
        else:
            user.password = make_password(new)
            user.save()
            messages.success(request, "Password changed successfully.")
            return redirect('view_profile')

    return render(request, 'profile/change_password.html')


#======================================   manage schedules   ======================================
def manage_schedule(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('login')

    user = get_object_or_404(User, id=user_id)
    if user.role != 'doctor':
        return redirect('view_profile')

    profile = get_object_or_404(DoctorProfile, user=user)

    if request.method == 'POST':
        profile.available_days = request.POST.get('available_days')
        profile.available_slots = request.POST.get('available_slots')
        profile.save()
        messages.success(request, "Schedule updated successfully.")
        return redirect('view_profile')

    return render(request, 'doctor/manage_schedule.html', {'profile': profile})
