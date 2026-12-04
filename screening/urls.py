"""URL routing for RetinaXAI screening and auth views."""

from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("upload/", views.upload_scan_view, name="upload_scan"),
    path("result/<int:pk>/", views.result_view, name="screening_result"),
    path("result/<int:pk>/verify/", views.toggle_verify_view, name="toggle_verify"),
    path("auth/register/", views.register_view, name="register"),
    path("auth/verify-otp/", views.verify_otp_view, name="verify_otp"),
    path("auth/login/", views.login_view, name="login"),
    path("auth/logout/", views.logout_view, name="logout"),
    path("auth/forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("auth/reset-password/", views.reset_password_view, name="reset_password"),
]
