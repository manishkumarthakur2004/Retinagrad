"""Forms and OpenCV image quality validation for RetinaXAI."""

import cv2
import numpy as np
from django import forms
from django.contrib.auth.models import User

from .models import Patient

BLUR_LAPLACIAN_THRESHOLD = 40.0


class RegisterForm(forms.Form):
    """User registration form with password confirmation."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Health worker ID or username"}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "clinic@example.org"}),
    )
    password = forms.CharField(
        min_length=6,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Minimum 6 characters"}),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Re-enter password"}),
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get("password")
        cpw = cleaned.get("confirm_password")
        if pw and cpw and pw != cpw:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned


class OTPVerifyForm(forms.Form):
    """6-digit OTP verification form."""

    otp = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(
            attrs={
                "class": "form-control text-center fs-4 fw-bold",
                "placeholder": "000000",
                "maxlength": "6",
                "autocomplete": "one-time-code",
            }
        ),
    )


class ForgotPasswordForm(forms.Form):
    """Request password reset OTP by email."""

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Registered email address"}),
    )


class ResetPasswordForm(forms.Form):
    """Verify OTP and set a new password."""

    otp = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(
            attrs={"class": "form-control text-center fw-bold", "placeholder": "6-digit OTP", "maxlength": "6"}
        ),
    )
    new_password = forms.CharField(
        min_length=6,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "New password (min 6 chars)"}),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Confirm new password"}),
    )

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get("new_password")
        cpw = cleaned.get("confirm_password")
        if pw and cpw and pw != cpw:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned


class PatientForm(forms.ModelForm):
    """Register a new rural patient for screening."""

    class Meta:
        model = Patient
        fields = ["patient_id", "full_name", "age", "gender", "village_district", "diabetes_years"]
        widgets = {
            "patient_id": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. RX-2026-001"}),
            "full_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Patient full name"}),
            "age": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 120}),
            "gender": forms.Select(attrs={"class": "form-select"}),
            "village_district": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Barabanki, UP"}),
            "diabetes_years": forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 80}),
        }


class FundusUploadForm(forms.Form):
    """Validates fundus image upload and rejects blurry images via OpenCV Laplacian variance."""

    fundus_image = forms.ImageField(
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
    )

    def clean_fundus_image(self):
        image_file = self.cleaned_data.get("fundus_image")
        if not image_file:
            return image_file

        raw_bytes = image_file.read()
        image_file.seek(0)

        np_arr = np.frombuffer(raw_bytes, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if img is None:
            raise forms.ValidationError("Invalid image file. Please upload a valid JPEG or PNG retinal fundus image.")

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if laplacian_var < BLUR_LAPLACIAN_THRESHOLD:
            raise forms.ValidationError(
                f"Image is too blurry for reliable DR grading (sharpness score: {laplacian_var:.1f}, "
                f"minimum required: {BLUR_LAPLACIAN_THRESHOLD:.0f}). Please recapture with better focus."
            )
        return image_file
