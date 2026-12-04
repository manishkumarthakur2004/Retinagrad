"""Django Admin customization for RetinaXAI."""

from django.contrib import admin
from .models import EmailOTP, Patient, ScreeningRecord


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("patient_id", "full_name", "age", "gender", "village_district", "diabetes_years", "created_at")
    list_filter = ("gender", "village_district", "created_at")
    search_fields = ("patient_id", "full_name", "village_district")


@admin.register(ScreeningRecord)
class ScreeningRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "predicted_grade", "confidence_score", "doctor_verified", "screened_at")
    list_filter = ("predicted_grade", "doctor_verified", "screened_at")
    search_fields = ("patient__patient_id", "patient__full_name", "patient__village_district")


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ("user", "otp", "created_at")
    search_fields = ("user__username", "user__email")
