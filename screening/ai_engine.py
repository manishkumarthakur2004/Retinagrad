"""CPU-safe PyTorch ResNet50 + Grad-CAM + Groq LLM clinical co-pilot engine."""

import logging
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np
import torch
import torch.nn as nn
from django.conf import settings
from pytorch_grad_cam import GradCAM
from pytorch_grad_cam.utils.image import show_cam_on_image
from pytorch_grad_cam.utils.model_targets import ClassifierOutputTarget
from torchvision import models, transforms

logger = logging.getLogger(__name__)

DR_GRADE_LABELS = {
    0: "No DR",
    1: "Mild NPDR",
    2: "Moderate NPDR",
    3: "Severe NPDR",
    4: "Proliferative DR",
}

_MODEL_INSTANCE = None
_DEVICE = torch.device("cpu")

_PREPROCESS = transforms.Compose(
    [
        transforms.ToPILImage(),
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)


def get_resnet50_model() -> nn.Module:
    """Load 5-class ResNet50 from weights/aptos_resnet50.pth if present, else clean fallback."""
    global _MODEL_INSTANCE
    if _MODEL_INSTANCE is not None:
        return _MODEL_INSTANCE

    model = models.resnet50(weights=None)
    model.fc = nn.Linear(model.fc.in_features, 5)

    weights_path = Path(settings.BASE_DIR) / "weights" / "aptos_resnet50.pth"
    if weights_path.exists():
        try:
            checkpoint = torch.load(weights_path, map_location=_DEVICE, weights_only=True)
            if isinstance(checkpoint, dict) and "state_dict" in checkpoint:
                checkpoint = checkpoint["state_dict"]
            elif isinstance(checkpoint, dict) and "model_state_dict" in checkpoint:
                checkpoint = checkpoint["model_state_dict"]
            model.load_state_dict(checkpoint, strict=False)
            logger.info("Loaded APTOS ResNet50 weights from %s", weights_path)
        except Exception as exc:
            logger.warning("Failed to load weights from %s (%s). Using initialized fallback.", weights_path, exc)
    else:
        logger.info("weights/aptos_resnet50.pth not found; initialized 5-class ResNet50 fallback on CPU.")

    model.to(_DEVICE)
    model.eval()
    _MODEL_INSTANCE = model
    return _MODEL_INSTANCE


def analyze_fundus_image(fundus_image_path: str, output_filename: str) -> Tuple[int, float, str]:
    """Run ResNet50 inference and Grad-CAM overlay on a retinal fundus image."""
    model = get_resnet50_model()

    bgr_img = cv2.imread(str(fundus_image_path))
    if bgr_img is None:
        raise ValueError(f"Could not read fundus image at {fundus_image_path}")

    rgb_img = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
    resized_rgb = cv2.resize(rgb_img, (224, 224))
    rgb_float = np.float32(resized_rgb) / 255.0

    input_tensor = _PREPROCESS(rgb_img).unsqueeze(0).to(_DEVICE)

    with torch.no_grad():
        logits = model(input_tensor)
        probs = torch.softmax(logits, dim=1)[0]
        predicted_grade = int(torch.argmax(probs).item())
        confidence_score = float(probs[predicted_grade].item() * 100.0)

    # Grad-CAM requires gradients through layer4[-1]
    target_layers = [model.layer4[-1]]
    with GradCAM(model=model, target_layers=target_layers) as cam:
        grayscale_cam = cam(input_tensor=input_tensor, targets=[ClassifierOutputTarget(predicted_grade)])[0]

    cam_overlay_rgb = show_cam_on_image(rgb_float, grayscale_cam, use_rgb=True)
    cam_overlay_bgr = cv2.cvtColor(cam_overlay_rgb, cv2.COLOR_RGB2BGR)

    gradcam_dir = Path(settings.MEDIA_ROOT) / "gradcam"
    gradcam_dir.mkdir(parents=True, exist_ok=True)
    out_path = gradcam_dir / output_filename
    cv2.imwrite(str(out_path), cam_overlay_bgr)

    return predicted_grade, round(confidence_score, 2), f"gradcam/{output_filename}"


def _offline_fallback_summary(grade: int, confidence: float) -> str:
    """Graceful clinical triage fallback when GROQ_API_KEY is missing or unreachable."""
    guides = {
        0: (
            f"- **Clinical Meaning:** No Diabetic Retinopathy detected (Grade 0, {confidence:.1f}% confidence). Retinal vessels appear within normal screening limits.\n"
            "- **Referral Urgency:** Routine — Schedule annual retinal re-screening at the primary health centre.\n"
            "- **Lifestyle Advice:** Maintain HbA1c below 7%, monitor blood pressure regularly, and adhere to prescribed diabetes medication.\n"
            "- **सरल हिंदी सलाह:** आपकी आँखों की जांच में अभी डायबिटिक रेटिनोपैथी के कोई लक्षण नहीं मिले हैं। अपनी शुगर और ब्लड प्रेशर को नियंत्रण में रखें और साल में एक बार आँखों की जांच जरूर कराएं।"
        ),
        1: (
            f"- **Clinical Meaning:** Mild Non-Proliferative DR (Grade 1, {confidence:.1f}% confidence). Early microaneurysms may be present.\n"
            "- **Referral Urgency:** Non-Urgent — Repeat fundus screening in 6–9 months or refer for routine ophthalmologist review.\n"
            "- **Lifestyle Advice:** Tighten blood sugar and blood pressure control, avoid tobacco, and follow a low-glycemic rural diet.\n"
            "- **सरल हिंदी सलाह:** आपकी आँखों में डायबिटीज का शुरुआती असर (हल्की रेटिनोपैथी) दिखा है। घबराएं नहीं, दवा समय पर लें और 6 से 9 महीने में दोबारा आँखों की जांच कराएं।"
        ),
        2: (
            f"- **Clinical Meaning:** Moderate Non-Proliferative DR (Grade 2, {confidence:.1f}% confidence). Retinal microvascular changes require specialist evaluation.\n"
            "- **Referral Urgency:** Priority (Within 2–4 Weeks) — Refer patient to the district hospital ophthalmology clinic.\n"
            "- **Lifestyle Advice:** Strict glycemic and lipid control, daily blood pressure monitoring, and immediate reporting of any blurred vision.\n"
            "- **सरल हिंदी सलाह:** आपकी आँखों में डायबिटीज का मध्यम असर पाया गया है। कृपया 2 से 4 सप्ताह के भीतर जिला अस्पताल के नेत्र रोग विशेषज्ञ को अवश्य दिखाएं।"
        ),
        3: (
            f"- **Clinical Meaning:** Severe Non-Proliferative DR (Grade 3, {confidence:.1f}% confidence). High risk of progression to sight-threatening retinopathy.\n"
            "- **Referral Urgency:** URGENT (Within 7 Days) — Immediate referral to a tertiary eye care centre / retina specialist.\n"
            "- **Lifestyle Advice:** Do not miss insulin/diabetes doses, avoid heavy straining, and attend the specialist appointment without delay.\n"
            "- **सरल हिंदी सलाह:** आपकी आँखों की नसों में डायबिटीज का गंभीर असर है, जिससे रोशनी को खतरा हो सकता है। कृपया 7 दिनों के अंदर बड़े अस्पताल के आँखों के डॉक्टर से तुरंत मिलें।"
        ),
        4: (
            f"- **Clinical Meaning:** Proliferative Diabetic Retinopathy (Grade 4, {confidence:.1f}% confidence). Abnormal fragile retinal vessels detected with high risk of vision loss.\n"
            "- **Referral Urgency:** EMERGENCY (Within 24–72 Hours) — Immediate ophthalmology referral for laser/anti-VEGF evaluation.\n"
            "- **Lifestyle Advice:** Avoid strenuous physical exertion, keep blood sugar stable, and travel to the referral eye hospital immediately.\n"
            "- **सरल हिंदी सलाह:** आपकी आँखों में डायबिटीज का बहुत गंभीर स्तर पाया गया है जिससे अचानक रोशनी जा सकती है। बिना देरी किए अगले 1 से 3 दिनों में नजदीकी बड़े नेत्र अस्पताल में इलाज के लिए जाएं।"
        ),
    }
    return guides.get(grade, guides[0])


def generate_clinical_summary(grade: int, confidence: float, patient) -> str:
    """Generate a 4-bullet bilingual triage guide using Groq llama-3.3-70b-versatile or offline fallback."""
    api_key = getattr(settings, "GROQ_API_KEY", "")
    if not api_key:
        return _offline_fallback_summary(grade, confidence)

    grade_name = DR_GRADE_LABELS.get(grade, "Unknown")
    prompt = (
        "You are an ophthalmology clinical co-pilot assisting a rural health worker in India.\n"
        f"Patient: Age {patient.age}, Gender {patient.get_gender_display()}, "
        f"Diabetes duration: {patient.diabetes_years} years, District: {patient.village_district}.\n"
        f"AI Screening Result: Grade {grade} ({grade_name}) with {confidence:.1f}% confidence.\n\n"
        "Respond with EXACTLY 4 concise markdown bullet points:\n"
        "1. **Clinical Meaning:** (1-2 sentences)\n"
        "2. **Referral Urgency:** (clear timeframe for rural clinic)\n"
        "3. **Lifestyle Advice:** (practical diet/sugar/BP guidance)\n"
        "4. **सरल हिंदी सलाह:** (exactly 2 simple sentences in Hindi Devanagari script for the patient)\n"
    )

    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=400,
        )
        content = response.choices[0].message.content
        if content and content.strip():
            return content.strip()
    except Exception as exc:
        logger.warning("Groq API call failed (%s). Falling back to offline clinical summary.", exc)

    return _offline_fallback_summary(grade, confidence)
