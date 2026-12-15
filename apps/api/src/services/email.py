import base64
import html
from datetime import datetime
import re
from pathlib import Path
from urllib.parse import quote, urlparse
from uuid import uuid4

import aiohttp
from decouple import config
from jinja2 import Environment, FileSystemLoader, select_autoescape

from src import logger
from src.services.settings_service import settings_service

AUTH_KEY = config("EMAIL_AUTH_KEY").strip('"')
URL = config("EMAIL_API_URL").strip('"')
SENDER_ADDRESS = config("EMAIL_SENDER_ADDRESS").strip('"')
SENDER_NAME = config("EMAIL_SENDER_NAME").strip('"')

EMAIL_TEMPLATE_DIR = (
    Path(__file__).parent.parent.parent / "client" / "email_template"
)
IMAGES_DIR = Path(__file__).parent.parent.parent / "client" / "images"


def _app_base_url() -> str:
    return (config("APP_BASE_URL", default="") or "").rstrip("/")


def app_open_url(path: str = "/") -> str:
    """https://<club host>/app?to=<in-app path>: opens TYB Golf on that
    screen (universal / app link, or the /app page which opens the app or
    sends the golfer to the store). Empty when APP_BASE_URL isn't set."""
    base = _app_base_url()
    if not base:
        return ""
    target = path if str(path or "").startswith("/") else "/"
    return f"{base}/app?to={quote(target, safe='/')}"


class Email:
    def __init__(self, templates, authorization_key, url):
        self.templates = templates
        self.authorization_key = authorization_key
        self.url = url
        # Initialize Jinja2 environment
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(EMAIL_TEMPLATE_DIR)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        # Every email button opens the app (never the admin web): templates
        # call app_url("/player/membership").
        self.jinja_env.globals["app_url"] = app_open_url

    def _image_to_base64_data_uri(self, image_filename: str) -> str:
        """Convert image file to base64 data URI for embedding in emails."""
        image_path = IMAGES_DIR / image_filename
        if not image_path.exists():
            logger.warning(f"Image file not found: {image_path}")
            return ""

        # Determine MIME type based on file extension
        ext = image_path.suffix.lower()
        mime_types = {
            ".webp": "image/webp",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".svg": "image/svg+xml",
        }
        mime_type = mime_types.get(ext, "image/png")

        try:
            with open(image_path, "rb") as f:
                image_data = f.read()
                image_base64 = base64.b64encode(image_data).decode("utf-8")
                return f"data:{mime_type};base64,{image_base64}"
        except Exception as e:
            logger.error(f"Error converting image to base64: {e}")
            return ""

    def _is_email_safe_image_url(self, image_url: str) -> bool:
        """
        Only allow publicly reachable HTTP(S) URLs for email image tags.
        Local/private hosts like localhost/127.0.0.1 are not usable by recipients.
        """
        if not image_url:
            return False
        try:
            parsed = urlparse(str(image_url).strip())
            if parsed.scheme not in ("http", "https"):
                return False
            host = (parsed.hostname or "").lower()
            if not host:
                return False
            blocked_hosts = {"localhost", "127.0.0.1", "0.0.0.0", "minio", "s3"}
            if host in blocked_hosts:
                return False
            if host.endswith(".local"):
                return False
            return True
        except Exception:
            return False

    def _normalize_data_uri_image(self, value: str) -> str:
        """
        Accepts either a full data URI or raw base64 image and returns a data URI.
        """
        if not isinstance(value, str):
            return ""
        trimmed = value.strip()
        if not trimmed:
            return ""
        if trimmed.startswith("data:image/"):
            return trimmed
        # If it's raw base64, default to PNG MIME type.
        if re.fullmatch(r"[A-Za-z0-9+/=\s]+", trimmed):
            compact = re.sub(r"\s+", "", trimmed)
            return f"data:image/png;base64,{compact}"
        return trimmed

    def _extract_inline_images(self, html_content: str):
        """
        Convert data:image/*;base64,... sources into ZeptoMail inline_images entries
        and rewrite HTML img src to cid:<id>.
        """
        if not html_content:
            return html_content, []

        inline_images = []
        seen = {}
        pattern = re.compile(
            r'src=["\'](data:(image/[a-zA-Z0-9.+-]+);base64,([^"\']+))["\']',
            re.IGNORECASE,
        )

        def repl(match):
            full_src = match.group(1)
            mime_type = (match.group(2) or "image/png").lower()
            content = re.sub(r"\s+", "", match.group(3) or "")
            if not content:
                return match.group(0)
            key = f"{mime_type}:{content[:64]}"
            cid = seen.get(key)
            if not cid:
                cid = f"img-{uuid4().hex}"
                seen[key] = cid
                inline_images.append(
                    {
                        "cid": cid,
                        "mime_type": mime_type,
                        "content": content,
                    }
                )
            return f'src="cid:{cid}"'

        updated_html = pattern.sub(repl, html_content)
        return updated_html, inline_images

    async def _get_common_context(self) -> dict:
        """Get common context variables for all templates from system settings."""
        try:
            app_name = await settings_service.get_app_name()
            support_email = await settings_service.get_support_email()
            app_logo_url = await settings_service.get_app_logo_url()
        except Exception:
            # Fallback to config if settings service fails
            app_name = config("PRODUCT_NAME", default="TYB Golf")
            support_email = config("SUPPORT_EMAIL", default="")
            app_logo_url = ""

        logo_src = ""
        if self._is_email_safe_image_url(app_logo_url):
            logo_src = app_logo_url
        else:
            # Fallback to local packaged logo; this will be converted to CID inline image.
            logo_src = self._image_to_base64_data_uri("logo.png")

        return {
            "image_tyb": logo_src,
            "current_year": datetime.now().year,
            "club_name": config("CLUB_NAME", default="TYB International Golf & Country Club"),
            "product_name": app_name,
            "team_name": f"{app_name} Team",
            "support_email": support_email,
            "support_id": support_email,
            "app_link": await settings_service.get_google_play_link(),
            "website_link": await settings_service.get_website_link(),
        }

    async def _send_email(
        self,
        template_key,
        recipient_email,
        recipient_name,
        merge_info,
        use_template_file: bool = False,
        template_filename: str = None,
        attachments: list | None = None,
    ):
        """
        Send email using either template_id or HTML template file.
        `attachments`: [{"name", "mime_type", "content" (base64)}].
        """

        if use_template_file:
            # ZeptoMail HTML email format
            payload = {
                "from": {
                    "address": SENDER_ADDRESS,
                    "name": SENDER_NAME,
                },
                "to": [
                    {
                        "email_address": {
                            "address": recipient_email,
                            "name": recipient_name,
                        }
                    }
                ],
            }
        else:
            # ZeptoMail template email format
            payload = {
                "from": {
                    "address": SENDER_ADDRESS,
                    "name": SENDER_NAME,
                },
                "to": [
                    {
                        "email_address": {
                            "address": recipient_email,
                            "name": recipient_name,
                        }
                    }
                ],
            }

        if use_template_file:
            if not template_filename:
                logger.error(
                    "template_filename is required when use_template_file is True"
                )
                return False
            try:
                # Load template using Jinja2
                template = self.jinja_env.get_template(template_filename)
                
                # Add common data to merge_info
                common_context = await self._get_common_context()
                full_variables = {
                    **common_context,
                    **merge_info
                }
                # Brand details come from System Settings. Many callers still
                # pass their own with placeholder defaults ("GolfApp",
                # support@golfapp.com), which must never reach members.
                for brand_key in ("product_name", "team_name", "support_email", "support_id"):
                    if common_context.get(brand_key):
                        full_variables[brand_key] = common_context[brand_key]
                passed_link = str(merge_info.get("app_link") or "")
                if not passed_link or "golfapp.com" in passed_link:
                    full_variables["app_link"] = common_context.get("app_link") or ""

                # Normalize dynamic QR/logo-like image variables to valid data URIs where possible.
                for image_key in ("qr_code", "image_tyb"):
                    if image_key in full_variables and full_variables[image_key]:
                        full_variables[image_key] = self._normalize_data_uri_image(
                            str(full_variables[image_key])
                        )
                
                # Render template
                html_content = template.render(**full_variables)
                html_content, inline_images = self._extract_inline_images(html_content)
                
                payload["htmlbody"] = html_content
                if inline_images:
                    payload["inline_images"] = inline_images
                # Callers rarely pass a subject; fall back to the template's
                # own <title> block rather than a bare "Email".
                payload["subject"] = merge_info.get("subject") or self._html_title(
                    html_content
                ) or common_context.get("product_name") or "TYB Golf"
                logger.debug(f"Using HTML template file: {template_filename}")
            except Exception as e:
                logger.error(f"Error processing template file {template_filename}: {e}")
                return False
        else:
            payload["mail_template_key"] = template_key
            payload["merge_info"] = merge_info
            logger.debug(f"Using template_id: {template_key}")

        if attachments:
            payload["attachments"] = attachments

        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            "authorization": self.authorization_key,
        }

        # Use different URL for HTML template files - strip /template from URL
        api_url = self.url
        if use_template_file:
            # Remove /template from the end of the URL for HTML template files
            if api_url.endswith('/template'):
                api_url = api_url[:-9]  # Remove '/template'
            elif api_url.endswith('/template/'):
                api_url = api_url[:-10]  # Remove '/template/'
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    api_url, json=payload, headers=headers
                ) as response:
                    if not 200 <= response.status < 300:
                        logger.error("Email delivery refused (provider HTTP %s)", response.status)
                        return False
                    return True
        except Exception as e:
            logger.error("Email delivery failed (%s)", type(e).__name__)
            return False

    async def send_new_user_details(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.account_creation.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.account_creation.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_reset_password_verification(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.reset_password_verification.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.reset_password_verification.get(
                "template_id"
            ),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_password_change_notification(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.reset_password_success.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.reset_password_success.get(
                "template_id"
            ),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_staff_sign_in_code(self, email: str, code: str, minutes: int) -> bool:
        return await self._send_email(
            template_key=None,
            recipient_email=email,
            recipient_name="",
            merge_info={"subject": "TYB admin sign-in code", "code": code, "minutes": minutes},
            use_template_file=True,
            template_filename="staff_sign_in_code.html",
        )

    async def send_email_verification(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.email_verification.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.email_verification.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_set_password_email(self, recipient_email, recipient_name, template_variables: dict):
        """New account: sign-in details plus a one-time link to set a password."""
        return await self._send_email(
            template_key=self.templates.set_password.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=True,
            template_filename=self.templates.set_password.get("template_filename"),
        )

    async def send_admin_password_reset_email(self, recipient_email, recipient_name, template_variables: dict):
        """Staff reset the password: the temporary one is in the message."""
        return await self._send_email(
            template_key=self.templates.admin_password_reset.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=True,
            template_filename=self.templates.admin_password_reset.get("template_filename"),
        )

    async def send_staff_message(self, recipient_email, recipient_name, message: dict, greeting_name: str = ""):
        """A structured message written by staff (manual send or broadcast)."""
        first = next((p.get("body", "") for p in message.get("sections", []) if p.get("body")), "")
        return await self._send_email(
            template_key="",
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info={
                "subject": message["subject"],
                "heading": message.get("heading") or "",
                "preheader": " ".join(first.split())[:110],
                "greeting_name": greeting_name if message.get("greeting") else "",
                "sections": message["sections"],
                "button": message.get("button"),
                "note": message.get("note") or "",
            },
            use_template_file=True,
            template_filename="staff_message.html",
        )

    async def send_welcome_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.welcome_email.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.welcome_email.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_starter_guest_welcome_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.starter_guest_welcome.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.starter_guest_welcome.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_tee_time_reminder(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_config = self.templates.tee_time_reminder
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "TEE_TIME_REMINDER template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_guest_invitation_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_config = self.templates.guest_invitation
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "GUEST_INVITATION template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_general_guest_invitation_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        """
        Send a general guest invitation email (for joining the app, not a specific round).
        Uses a different template from round-specific guest invitations.
        """
        template_config = self.templates.general_guest_invitation
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "GENERAL_GUEST_INVITATION template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_connection_request_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        """
        Send a connection request email.
        """
        template_config = self.templates.connection_request
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "CONNECTION_REQUEST template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_round_invitation_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        """
        Send a round invitation email to an existing account.
        """
        template_config = self.templates.round_invitation
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "ROUND_INVITATION template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_payment_confirmation_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_config = self.templates.payment_confirmed
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "PAYMENT_CONFIRMED template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_tee_time_payment_success_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.tee_time_payment_success.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.tee_time_payment_success.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_tee_time_payment_failed_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_filename = (
            self.templates.tee_time_payment_failed.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=self.templates.tee_time_payment_failed.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_membership_activated_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_config = self.templates.membership_activated
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "MEMBERSHIP_ACTIVATED template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_membership_expiry_reminder_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        template_config = self.templates.membership_expiry_reminder
        if not use_template_file and not template_config.get("template_id"):
            logger.warning(
                "MEMBERSHIP_EXPIRY_REMINDER template is not configured; skipping email send"
            )
            return False
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_admin_payment_notification_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        """
        Send admin payment notification email using the dedicated admin template.
        """
        template_config = self.templates.admin_payment_notification
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_wallet_credit_receipt_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        """
        Send the wallet credit receipt email (golfer or admin recipient,
        distinguished by the `admin_notification` template variable).
        """
        template_config = self.templates.wallet_credit_receipt
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_wallet_deposit_receipt_email(
        self,
        recipient_email,
        recipient_name,
        template_variables: dict,
        use_template_file: bool = True,
    ):
        """
        Send the receipt for a golfer's own wallet deposit (self-service
        top-up). Deliberately a separate template from the admin wallet
        credit receipt, so a deposit never reads as an admin credit.
        """
        template_config = self.templates.wallet_deposit_receipt
        template_filename = (
            template_config.get("template_filename")
            if use_template_file
            else None
        )
        return await self._send_email(
            template_key=template_config.get("template_id"),
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=template_variables,
            use_template_file=use_template_file,
            template_filename=template_filename,
        )

    async def send_notification_email(
        self,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        message: str,
        template_variables: dict | None = None,
        action_url: str | None = None,
        attachments: list | None = None,
    ) -> bool:
        """Generic notification (club news, billing, support, booking
        notices...) rendered with the shared notification.html layout."""
        variables = dict(template_variables or {})
        variables.update(
            {
                "subject": subject,
                "message": message or "",
                "recipient_name": (recipient_name or "").split(" ")[0] or None,
                "action_link": await self._email_action_link(action_url),
                "action_label": variables.get("action_label") or "View details",
            }
        )
        return await self._send_email(
            template_key=None,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            merge_info=variables,
            use_template_file=True,
            template_filename="notification.html",
            attachments=attachments,
        )

    @staticmethod
    def _html_title(html_content: str) -> str | None:
        """The rendered <title> (top-level {% set %}s included), unescaped,
        used as the subject when the caller gives none."""
        match = re.search(r"<title>(.*?)</title>", html_content or "", re.S | re.I)
        if not match:
            return None
        return " ".join(html.unescape(match.group(1)).split()) or None

    async def _email_action_link(self, action_url: str | None) -> str | None:
        """A button link that opens the app on the right screen: club news
        via its shareable /news/<id> link, any other in-app path via /app.
        Absolute URLs (already a web page) are kept."""
        if not action_url:
            return None
        url = str(action_url).strip()
        if url.startswith("https://") or url.startswith("http://"):
            return url
        match = re.search(r"news-detail\?id=([A-Za-z0-9-]+)", url)
        if match:
            base = _app_base_url()
            return f"{base}/news/{match.group(1)}" if base else None
        if url.startswith("/"):
            return app_open_url(url) or None
        return None


class Email_Templates:
    account_creation = {
        "template_id": config("ACCOUNT_CREATION"),
        "template_filename": "account_creation.html",
    }
    reset_password_verification = {
        "template_id": config("PASSWORD_RESET"),
        "template_filename": "reset_password_verification.html",
    }
    reset_password_success = {
        "template_id": config("PASSWORD_RESET_SUCCESS"),
        "template_filename": "reset_password_success.html",
    }
    email_verification = {
        "template_id": config("EMAIL_VERIFY"),
        "template_filename": "email_verification.html",
    }
    set_password = {
        "template_id": config("SET_PASSWORD_EMAIL", default=""),
        "template_filename": "set_password.html",
    }
    admin_password_reset = {
        "template_id": config("ADMIN_PASSWORD_RESET", default=""),
        "template_filename": "admin_password_reset.html",
    }
    welcome_email = {
        "template_id": config("WELCOME_EMAIL"),
        "template_filename": "welcome_email.html",
    }
    starter_guest_welcome = {
        "template_id": config("STARTER_GUEST_WELCOME", default=""),
        "template_filename": "starter_guest_welcome.html",
    }
    tee_time_reminder = {
        "template_id": config("TEE_TIME_REMINDER", default=""),
        "template_filename": "tee_time_reminder.html",
    }
    guest_invitation = {
        "template_id": config("GUEST_INVITATION", default=""),
        "template_filename": "guest_invitation.html",
    }
    general_guest_invitation = {
        "template_id": config("GENERAL_GUEST_INVITATION", default=""),
        "template_filename": "general_guest_invitation.html",
    }
    connection_request = {
        "template_id": config("CONNECTION_REQUEST", default=""),
        "template_filename": "connection_request.html",
    }
    round_invitation = {
        "template_id": config("ROUND_INVITATION", default=""),
        "template_filename": "round_invitation.html",
    }
    payment_confirmed = {
        "template_id": config("PAYMENT_CONFIRMED", default=""),
        "template_filename": "payment_confirmed.html",
    }
    tee_time_payment_success = {
        "template_id": config("TEE_TIME_PAYMENT_SUCCESS", default=""),
        "template_filename": "tee_time_payment_success.html",
    }
    tee_time_payment_failed = {
        "template_id": config("TEE_TIME_PAYMENT_FAILED", default=""),
        "template_filename": "tee_time_payment_failed.html",
    }
    membership_activated = {
        "template_id": config("MEMBERSHIP_ACTIVATED", default=""),
        "template_filename": "membership_activated.html",
    }
    membership_expiry_reminder = {
        "template_id": config("MEMBERSHIP_EXPIRY_REMINDER", default=""),
        "template_filename": "membership_expiry_reminder.html",
    }
    admin_payment_notification = {
        "template_id": config("ADMIN_PAYMENT_NOTIFICATION", default=""),
        "template_filename": "admin_payment_notification.html",
    }
    wallet_credit_receipt = {
        "template_id": config("WALLET_CREDIT_RECEIPT", default=""),
        "template_filename": "wallet_credit_receipt.html",
    }
    wallet_deposit_receipt = {
        "template_id": config("WALLET_DEPOSIT_RECEIPT", default=""),
        "template_filename": "wallet_deposit_receipt.html",
    }


templates = Email_Templates()

sender = Email(
    templates=templates,
    authorization_key=AUTH_KEY,
    url=URL,
)
