"""Views for authentication, OTP verification, and DR screening workflow."""

import json
import random
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .ai_engine import analyze_fundus_image, generate_clinical_summary
from .forms import (
    ForgotPasswordForm,
    FundusUploadForm,
    OTPVerifyForm,
    PatientForm,
    RegisterForm,
    ResetPasswordForm,
)
from .models import EmailOTP, Patient, ScreeningRecord


def _send_otp_email(user: User, purpose: str) -> str:
    """Generate a 6-digit OTP, save it to EmailOTP, and send via Django send_mail."""
    otp_code = f"{random.randint(100000, 999999)}"
    EmailOTP.objects.update_or_create(user=user, defaults={"otp": otp_code})
    subject = f"RetinaXAI - {purpose} OTP"
    body = (
        f"Hello {user.username},\n\n"
        f"Your 6-digit RetinaXAI {purpose} OTP is: {otp_code}\n"
        "This code is valid for 15 minutes.\n\n"
        "Regards,\nRetinaXAI Rural Screening Team"
    )
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
    return otp_code


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data["username"],
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
                is_active=False,
            )
            _send_otp_email(user, "Account Verification")
            request.session["pending_otp_user_id"] = user.id
            messages.info(request, "A 6-digit OTP has been sent to your email. Please verify to activate your account.")
            return redirect("verify_otp")
    else:
        form = RegisterForm()

    return render(request, "auth/register.html", {"form": form})


def verify_otp_view(request):
    user_id = request.session.get("pending_otp_user_id")
    if not user_id:
        messages.warning(request, "No pending verification found. Please register or log in.")
        return redirect("login")

    user = get_object_or_404(User, id=user_id)
    if request.method == "POST":
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            otp_obj = EmailOTP.objects.filter(user=user).first()
            if otp_obj and not otp_obj.is_expired() and otp_obj.otp == form.cleaned_data["otp"].strip():
                user.is_active = True
                user.save(update_fields=["is_active"])
                otp_obj.delete()
                request.session.pop("pending_otp_user_id", None)
                messages.success(request, "Email verified! You can now log in.")
                return redirect("login")
            messages.error(request, "Invalid or expired OTP. Please try again.")
    else:
        form = OTPVerifyForm()

    return render(request, "auth/verify_otp.html", {"form": form, "email": user.email})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect("dashboard")

        # Provide helpful feedback if user exists but hasn't verified OTP yet
        inactive_user = User.objects.filter(username=username, is_active=False).first()
        if inactive_user and inactive_user.check_password(password):
            _send_otp_email(inactive_user, "Account Verification")
            request.session["pending_otp_user_id"] = inactive_user.id
            messages.warning(request, "Your account is not verified yet. A fresh OTP has been sent.")
            return redirect("verify_otp")

        messages.error(request, "Invalid username or password.")

    return render(request, "auth/login.html")


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login")


def forgot_password_view(request):
    if request.method == "POST":
        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"].strip().lower()
            user = User.objects.filter(email__iexact=email).first()
            if user:
                _send_otp_email(user, "Password Reset")
                request.session["reset_password_email"] = user.email
                messages.info(request, "A 6-digit password reset OTP has been sent to your email.")
                return redirect("reset_password")
            messages.error(request, "No account found with that email address.")
    else:
        form = ForgotPasswordForm()

    return render(request, "auth/forgot_password.html", {"form": form})


def reset_password_view(request):
    email = request.session.get("reset_password_email")
    if not email:
        messages.warning(request, "Please request a password reset OTP first.")
        return redirect("forgot_password")

    user = get_object_or_404(User, email__iexact=email)
    if request.method == "POST":
        form = ResetPasswordForm(request.POST)
        if form.is_valid():
            otp_obj = EmailOTP.objects.filter(user=user).first()
            if otp_obj and not otp_obj.is_expired() and otp_obj.otp == form.cleaned_data["otp"].strip():
                user.set_password(form.cleaned_data["new_password"])
                user.save()
                otp_obj.delete()
                request.session.pop("reset_password_email", None)
                messages.success(request, "Password reset successful. Please log in with your new password.")
                return redirect("login")
            messages.error(request, "Invalid or expired OTP.")
    else:
        form = ResetPasswordForm()

    return render(request, "auth/forgot_password.html", {"reset_form": form, "email": email, "step": "reset"})


@login_required
def dashboard_view(request):
    query = request.GET.get("q", "").strip()
    all_records = ScreeningRecord.objects.select_related("patient").all()

    total_screened = all_records.count()
    urgent_referrals = all_records.filter(predicted_grade__gte=3).count()
    verified_cases = all_records.filter(doctor_verified=True).count()

    grade_counts = [all_records.filter(predicted_grade=g).count() for g in range(5)]

    records = all_records
    if query:
        records = records.filter(
            Q(patient__patient_id__icontains=query)
            | Q(patient__full_name__icontains=query)
            | Q(patient__village_district__icontains=query)
        )

    context = {
        "total_screened": total_screened,
        "urgent_referrals": urgent_referrals,
        "verified_cases": verified_cases,
        "grade_counts_json": json.dumps(grade_counts),
        "records": records[:50],
        "query": query,
    }
    return render(request, "screening/dashboard.html", context)


@login_required
def upload_scan_view(request):
    existing_patients = Patient.objects.all()
    if request.method == "POST":
        selected_patient_id = request.POST.get("existing_patient", "").strip()
        upload_form = FundusUploadForm(request.POST, request.FILES)

        if selected_patient_id:
            patient = get_object_or_404(Patient, id=selected_patient_id)
            patient_form = PatientForm()
            patient_valid = True
        else:
            patient_form = PatientForm(request.POST)
            patient_valid = patient_form.is_valid()
            patient = None

        if patient_valid and upload_form.is_valid():
            if patient is None:
                patient = patient_form.save(commit=False)
                patient.created_by = request.user
                patient.save()

            record = ScreeningRecord(
                patient=patient,
                fundus_image=upload_form.cleaned_data["fundus_image"],
                predicted_grade=0,
                confidence_score=0.0,
                ai_clinical_summary="",
            )
            record.save()

            gradcam_filename = f"gradcam_{record.id}_{uuid.uuid4().hex[:8]}.jpg"
            grade, confidence, gradcam_rel_path = analyze_fundus_image(
                record.fundus_image.path, gradcam_filename
            )
            summary = generate_clinical_summary(grade, confidence, patient)

            record.predicted_grade = grade
            record.confidence_score = confidence
            record.gradcam_image = gradcam_rel_path
            record.ai_clinical_summary = summary
            record.save()

            messages.success(request, "Retinal scan analyzed successfully.")
            return redirect("screening_result", pk=record.pk)
    else:
        patient_form = PatientForm()
        upload_form = FundusUploadForm()

    return render(
        request,
        "screening/upload_scan.html",
        {
            "patient_form": patient_form,
            "upload_form": upload_form,
            "existing_patients": existing_patients,
        },
    )


@login_required
def result_view(request, pk: int):
    record = get_object_or_404(ScreeningRecord.objects.select_related("patient"), pk=pk)
    return render(request, "screening/result.html", {"record": record})


@login_required
@require_POST
def toggle_verify_view(request, pk: int):
    record = get_object_or_404(ScreeningRecord, pk=pk)
    record.doctor_verified = not record.doctor_verified
    record.save(update_fields=["doctor_verified"])
    status_label = "verified" if record.doctor_verified else "marked as pending verification"
    messages.success(request, f"Screening #{record.pk} {status_label}.")
    return redirect("screening_result", pk=record.pk)
