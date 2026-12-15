import io
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

import qrcode
from qrcode.image.pil import PilImage

from src import logger


def build_payment_qr_payload(
    payment_id: str,
    payment_reference: str,
    payment_type: str,
    related_id: Optional[str] = None,
    amount: Optional[float] = None,
    metadata: Optional[Dict[str, Any]] = None,
    verification_url: Optional[str] = None,
) -> Dict[str, Any]:
    payload = {
        "payment_id": str(payment_id),
        "payment_reference": payment_reference,
        "payment_type": payment_type,
        "timestamp": datetime.utcnow().isoformat(),
    }

    if related_id:
        payload["related_id"] = str(related_id)
    if amount is not None:
        payload["amount"] = float(amount)
    if verification_url:
        payload["verification_url"] = verification_url

    metadata = metadata or {}
    if not isinstance(metadata, dict):
        metadata = {}

    explicit_mappings = {
        "booking_id": metadata.get("booking_id"),
        "round_id": metadata.get("round_id"),
        "participant_id": metadata.get("participant_id"),
        "tee_time_id": metadata.get("tee_time_id"),
        "account_id": metadata.get("account_id"),
        "membership_id": metadata.get("membership_id"),
        "registration_id": metadata.get("registration_id"),
        "tournament_id": metadata.get("tournament_id"),
    }
    for key, value in explicit_mappings.items():
        if value:
            payload[key] = str(value)

    if "booking_id" not in payload and payment_type == "tee_time" and related_id:
        payload["booking_id"] = str(related_id)
    if "round_id" not in payload and payment_type == "green_fee" and related_id:
        payload["round_id"] = str(related_id)

    return payload


def generate_payment_qr_code(
    payment_id: str,
    payment_reference: str,
    payment_type: str,
    related_id: Optional[str] = None,
    amount: Optional[float] = None,
    metadata: Optional[Dict[str, Any]] = None,
    verification_url: Optional[str] = None,
    ) -> str:
    """
    Generate a QR code for payment verification.
    
    Args:
        payment_id: UUID of the payment
        payment_reference: Payment reference number
        payment_type: Type of payment (green_fee, tee_time, etc.)
        related_id: Related entity ID (round_id, booking_id, etc.)
        amount: Payment amount (optional)
    
    Returns:
        Base64-encoded QR code image data URI
    """
    try:
        qr_data_str = str(payment_reference).strip()
        if not qr_data_str:
            raise ValueError("payment_reference is required for QR generation")
        
        # Generate QR code
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data_str)
        qr.make(fit=True)
        
        # Create image
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Convert to base64 data URI
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        
        import base64
        
        img_base64 = base64.b64encode(buffer.read()).decode("utf-8")
        data_uri = f"data:image/png;base64,{img_base64}"
        
        return data_uri
        
    except Exception as e:
        logger.error(f"Failed to generate QR code: {e}")
        raise


def generate_verification_url(
    payment_reference: str,
    base_url: Optional[str] = None,
) -> str:
    """
    Generate a verification URL for the QR code.
    
    Args:
        payment_reference: Payment reference number
        base_url: Base URL for the application (optional)
    
    Returns:
        Verification URL string
    """
    if base_url:
        return f"{base_url}/verify/payment/{payment_reference}"
    return f"/verify/payment/{payment_reference}"
