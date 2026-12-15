from typing import Any, Dict, Optional

from src import Database, database
from src.core.manager import BaseManager
from .activation import ActivationService
from .repository import AuthenticationRepository
from .service import AuthenticationService


class AuthenticationManager(BaseManager):
    def __init__(self, db: Database = database):
        super().__init__(db)
        self.repository = AuthenticationRepository(db)
        self.service = AuthenticationService(self.repository)
        self.activation = ActivationService(self.repository, self.service)

    async def login(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return await self.service.login(payload)

    async def complete_web_login(self, challenge_id: str, code: str, context: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.complete_web_login(challenge_id, code, context)

    async def login_with_google(
        self, payload: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        return await self.service.login_with_google(payload)

    async def login_with_apple(
        self, payload: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        return await self.service.login_with_apple(payload)

    async def register(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.register(payload)

    async def refresh_token(
        self, refresh_token: str
    ) -> Optional[Dict[str, Any]]:
        return await self.service.refresh_token(refresh_token)

    async def logout(self, session_id: str) -> bool:
        return await self.service.logout(session_id)

    async def logout_all_sessions(self, account_id: str) -> bool:
        return await self.service.logout_all_sessions(account_id)

    async def change_password(
        self,
        account_id: str,
        old_password: str,
        new_password: str,
        confirm_new_password: str,
    ) -> bool:
        return await self.service.change_password(
            account_id, old_password, new_password, confirm_new_password
        )

    async def reset_password_request(self, email: str) -> Dict[str, Any]:
        return await self.service.reset_password_request(email)

    async def reset_password(
        self,
        otp: str,
        new_password: str,
        confirm_new_password: str,
        email: str,
    ) -> bool:
        return await self.service.reset_password(
            otp, new_password, confirm_new_password, email
        )

    async def send_email_verification_otp(self, email: str) -> Dict[str, Any]:
        return await self.service.send_email_verification_otp(email)

    async def verify_email(self, otp: str, email: str) -> bool:
        return await self.service.verify_email(otp, email)

    async def start_activation(
        self, tybid: str, ip_address: Optional[str], device_id: Optional[str]
    ) -> Dict[str, Any]:
        return await self.activation.start(tybid, ip_address, device_id)

    async def verify_activation(
        self, activation_id: Optional[str], code: str, tybid: Optional[str] = None
    ) -> Dict[str, Any]:
        return await self.activation.verify(activation_id, code, tybid)

    async def complete_activation(
        self, activation_token: str, password: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return await self.activation.complete(activation_token, password, payload)
