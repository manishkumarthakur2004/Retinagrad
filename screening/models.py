"""Database models for RetinaXAI diabetic retinopathy screening."""

from datetime import timedelta
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class EmailOTP(models.Model):
    """Stores 6-digit email verification / password reset OTP for a user."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="email_otp")
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now=True)

    def is_expired(self, minutes: int = 15) -> bool:
        return timezone.now() > self.created_at + timedelta(minutes=minutes)

    def __str__(self) -> str:
        return f"OTP for {self.user.username}"


class Patient(models.Model):
    """Rural patient registered by a clinic health worker or clinician."""

    GENDER_CHOICES = [
        ("M", "Male"),
        ("F", "Female"),
        ("O", "Other"),
    ]

    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="patients")
    patient_id = models.CharField(max_length=32, unique=True)
    full_name = models.CharField(max_length=150)
    age = models.PositiveSmallIntegerField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
    village_district = models.CharField(max_length=150)
    diabetes_years = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.patient_id} - {self.full_name}"


class ScreeningRecord(models.Model):
    """Stores a single fundus screening, Grad-CAM explanation, and AI clinical summary."""

    DR_GRADE_CHOICES = [
        (0, "No DR"),
        (1, "Mild NPDR"),
        (2, "Moderate NPDR"),
        (3, "Severe NPDR"),
        (4, "Proliferative DR"),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="screenings")
    fundus_image = models.ImageField(upload_to="fundus/")
    gradcam_image = models.ImageField(upload_to="gradcam/", blank=True)
    predicted_grade = models.IntegerField(choices=DR_GRADE_CHOICES)
    confidence_score = models.FloatField()
    ai_clinical_summary = models.TextField()
    doctor_verified = models.BooleanField(default=False)
    screened_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-screened_at"]

    @property
    def is_urgent(self) -> bool:
        return self.predicted_grade >= 3

    def __str__(self) -> str:
        return f"{self.patient.patient_id} | {self.get_predicted_grade_display()} ({self.confidence_score:.1f}%)"
