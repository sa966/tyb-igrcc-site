import asyncio
import json

from datetime import datetime

from typing import Any, Dict, List, Optional

from decouple import config


from oguild.log import Logger



from src import database

from src.core.websocket import manager

from src.services.email import sender as email_sender

from src.services.cache import cache

from src.services.push import push_service

from src.services.pubsub import redis_pubsub

from src.services.settings_service import settings_service



logger = Logger("notification_service").get_logger()





class NotificationService:

    """
    Service for publishing notifications via WebSocket, Redis pub/sub, and database storage.
    """



    def __init__(self):

        self.redis_pubsub = redis_pubsub

        self.db = database



    async def publish_user_notification(

        self,

        user_id: str,

        notification_type: str,

        title: str,

        message: str,

        data: Optional[Dict[str, Any]] = None,

        use_redis: bool = True,

        save_to_db: bool = True,

        is_action_required: bool = False,

        action_url: Optional[str] = None,

        expires_at: Optional[datetime] = None,

        send_push: bool = True,

        send_email: bool = False,

        push_token_type: str = "push",

        idempotency_key: Optional[str] = None,

        idempotency_ttl_seconds: Optional[int] = None,

        channels: Optional[Dict[str, Any]] = None,

        force_in_app: bool = False,

        force_push: bool = False,

    ):

        """
        Publish a notification to a specific user.
        Respects notification settings from system configuration.

        `channels` is a notification template's {push, in_app, email}
        switches: push / in-app are only sent when the template allows them,
        and email is sent when the template turns it on.

        `force_in_app` / `force_push` (default False = normal gating) skip the
        golfer's own notification settings and per-category switches for that
        channel. Used by club news (every post lands in the inbox; urgent
        posts and changes to an event the golfer RSVP'd to also push). They
        do not override `send_push=False` or the template `channels`.
        """

        push_enabled = True

        email_enabled = True

        in_app_enabled = True

        if idempotency_key:
            ttl = idempotency_ttl_seconds or config(
                "NOTIFICATION_IDEMPOTENCY_TTL_SECONDS", default=600, cast=int
            )
            try:
                if getattr(cache, "client", None) is not None:
                    redis_key = f"notification:idempotency:{user_id}:{idempotency_key}"
                    was_set = await cache.client.set(redis_key, "1", ex=ttl, nx=True)
                    if not was_set:
                        logger.debug(
                            f"Skipping duplicate notification user_id={user_id} key={idempotency_key}"
                        )
                        return
            except Exception as e:
                logger.error(
                    f"Idempotency check failed user_id={user_id} key={idempotency_key}: {e}"
                )

        try:

            notification_settings = await settings_service.get_user_notification_settings(user_id)

            push_enabled = notification_settings.get("notification_push_enabled", True)

            email_enabled = notification_settings.get("notification_email_enabled", True)

            in_app_enabled = notification_settings.get("notification_in_app_enabled", True)

        except Exception as e:

            logger.warning(f"Failed to check notification settings for user {user_id}: {e}")

        

        # The golfer's own per-category switches (Settings -> Notifications)
        # narrow the club-wide ones; account/security notices always go out.
        try:
            from src.modules.notification_center.prefs import category_preference

            category_prefs = await category_preference(self.db, user_id, notification_type)
            push_enabled = push_enabled and category_prefs["push"]
            in_app_enabled = in_app_enabled and category_prefs["in_app"]
        except Exception as e:
            logger.warning(f"Failed to check category preferences for user {user_id}: {e}")

        if force_in_app:
            in_app_enabled = True
        if force_push:
            push_enabled = True

        if isinstance(channels, dict):
            if channels.get("push") is False:
                send_push = False
            if channels.get("in_app") is False:
                in_app_enabled = False
            if channels.get("email") is True:
                send_email = True
            elif channels.get("email") is False:
                send_email = False

        serialized_data = self._serialize_data(data) if data else {}

        saved_notification = None



        notification = {

            "type": "notification",

            "notification_type": notification_type,

            "title": title,

            "message": message,

            "data": serialized_data,

            "timestamp": datetime.utcnow().isoformat(),

            "user_id": str(user_id),

            "action_url": action_url,

        }



        if save_to_db and in_app_enabled:

            saved_notification = await self._save_notification_to_db(

                user_id=user_id,

                notification_type=notification_type,

                title=title,

                message=message,

                data=serialized_data,

                is_action_required=is_action_required,

                action_url=action_url,

                expires_at=expires_at,

            )

            await self._record_delivery(

                account_id=user_id,

                notification_id=saved_notification.get("id") if saved_notification else None,

                channel="in_app",

                provider="websocket",

                status="sent",

                payload=notification,

            )



        if in_app_enabled:

                                                

            user_is_locally_connected = (

                user_id in manager.active_connections

                and len(manager.active_connections[user_id]) > 0

            )



            if user_is_locally_connected:

                                                                           

                try:

                    await manager.send_personal_message(

                        json.dumps(notification), user_id

                    )

                    logger.debug(

                        f"Sent direct WebSocket notification to user {user_id}"

                    )

                except Exception as e:

                    logger.error(f"Failed to send direct WebSocket message: {e}")

                    logger.error(f"Notification data: {notification}")

                    fully_serialized_notification = self._serialize_data(

                        notification

                    )

                    await manager.send_personal_message(

                        json.dumps(fully_serialized_notification), user_id

                    )

            elif use_redis:

                                                                                           

                try:

                    await self.redis_pubsub.publish_user_notification(

                        user_id, notification

                    )

                    logger.debug(

                        f"Published Redis notification for user {user_id}"

                    )

                except Exception as e:

                    logger.error(f"Failed to publish to Redis: {e}")

                                                            

                    fully_serialized_notification = self._serialize_data(

                        notification

                    )

                    await self.redis_pubsub.publish_user_notification(

                        user_id, fully_serialized_notification

                    )

            else:

                logger.warning(

                    f"User {user_id} not locally connected and Redis disabled - notification not sent"

                )



        if send_push and push_enabled:

            push_result = await push_service.send_user_push(

                user_id=user_id,

                title=title,

                message=message,

                # `type` rides along in the push payload's data dict so the
                # client can deep-link a tapped notification to the right
                # screen even when the app was backgrounded/killed — mirrors
                # the `notification_type` key already used for in-app/email.
                data={**serialized_data, "type": notification_type},
                action_url=action_url,

                notification_id=saved_notification.get("id") if saved_notification else None,

                token_type=push_token_type,

            )

            logger.debug(

                f"Push delivery for user {user_id} sent={push_result.get('sent')} failed={push_result.get('failed')}"

            )



        if send_email and email_enabled:

            await self._send_email_notification(

                user_id=user_id,
                notification_type=notification_type,

                title=title,

                message=message,

                data=serialized_data,
                action_url=action_url,

                notification_id=saved_notification.get("id") if saved_notification else None,

            )



        logger.info(

            f"Published notification to user {user_id}: {notification_type}"

        )



    def _serialize_data(self, data: Dict[str, Any]) -> Dict[str, Any]:

        """
        Serialize data by converting UUIDs and other non-serializable objects to strings.
        Handles all data types including nested structures.
        """

        if not data:

            return {}



        serialized = {}

        for key, value in data.items():

            if value is None:

                serialized[key] = None

            elif isinstance(value, (str, int, float, bool)):

                serialized[key] = value

            elif isinstance(value, dict):

                serialized[key] = self._serialize_data(value)

            elif isinstance(value, list):

                serialized[key] = [

                    self._serialize_item(item) for item in value

                ]

            else:

                serialized[key] = str(value)



        return serialized



    def _serialize_item(self, item: Any) -> Any:

        """
        Serialize a single item (used for list items).
        """

        if item is None:

            return None

        elif isinstance(item, (str, int, float, bool)):

            return item

        elif isinstance(item, dict):

            return self._serialize_data(item)

        elif isinstance(item, list):

            return [self._serialize_item(sub_item) for sub_item in item]

        else:

            return str(item)



    async def _save_notification_to_db(

        self,

        user_id: str,

        notification_type: str,

        title: str,

        message: str,

        data: Optional[Dict[str, Any]] = None,

        is_action_required: bool = False,

        action_url: Optional[str] = None,

        expires_at: Optional[datetime] = None,

    ) -> Optional[Dict[str, Any]]:

        """
        Save notification to database.
        """

        try:

                                                                     

            serialized_data = self._serialize_data(data) if data else None



            notification_data = {

                "user_id": user_id,

                "type": notification_type,

                "title": title,

                "message": message,

                "data": (

                    json.dumps(serialized_data) if serialized_data else None

                ),

                "is_action_required": is_action_required,

                "action_url": action_url,

                "expires_at": expires_at,

            }



            created = await self.db.commit(

                """
                INSERT INTO notifications (user_id, type, title, message, data, is_action_required, action_url, expires_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING *
                """,

                (

                    user_id,

                    notification_type,

                    title,

                    message,

                    notification_data["data"],

                    is_action_required,

                    action_url,

                    expires_at,

                ),

            )

            return created if isinstance(created, dict) else None



        except Exception as e:

            logger.error(f"Failed to save notification to database: {e}")

            return None



    async def _record_delivery(

        self,

        account_id: str,

        notification_id: Optional[str],

        channel: str,

        provider: str,

        status: str,

        payload: Optional[Dict[str, Any]] = None,

        error_message: Optional[str] = None,

    ):

        try:

            await self.db.commit(

                """
                INSERT INTO notification_deliveries (
                    notification_id,
                    account_id,
                    channel,
                    provider,
                    status,
                    error_message,
                    payload,
                    sent_at
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, CASE WHEN $5::varchar = 'sent' THEN CURRENT_TIMESTAMP ELSE NULL END)
                """,

                (

                    notification_id,

                    account_id,

                    channel,

                    provider,

                    status,

                    error_message,

                    json.dumps(payload) if isinstance(payload, dict) else payload,

                ),

            )

        except Exception as e:

            logger.error(f"Failed to record notification delivery: {e}")



    async def _send_email_notification(

        self,

        user_id: str,
        notification_type: str,

        title: str,

        message: str,

        data: Optional[Dict[str, Any]],
        action_url: Optional[str],
        notification_id: Optional[str],

    ):

        account = await self.db.select(

            "SELECT email, first_name, last_name FROM accounts WHERE id = $1",

            (user_id,),

        )

        if not account:

            await self._record_delivery(

                account_id=user_id,

                notification_id=notification_id,

                channel="email",

                provider="zeptomail",

                status="skipped",

                payload={"title": title, "message": message, "data": data or {}},

                error_message="Account not found",

            )

            return



        user = account[0]

        email = user.get("email")

        if not email:

            await self._record_delivery(

                account_id=user_id,

                notification_id=notification_id,

                channel="email",

                provider="zeptomail",

                status="skipped",

                payload={"title": title, "message": message, "data": data or {}},

                error_message="No recipient email",

            )

            return



        recipient_name = (

            f"{user.get('first_name') or ''} {user.get('last_name') or ''}".strip()

            or email

        )

        template_variables = {
            "subject": title,
            "message": message,
            "first_name": user.get("first_name") or recipient_name,
            "round_name": (data or {}).get("round_name"),
            "inviter_name": (data or {}).get("inviter_name"),
            "payment_required": (data or {}).get("payment_required"),
            "green_fee_amount": (data or {}).get("green_fee_amount"),
            "action_url": action_url,
            "payment_amount": (data or {}).get("payment_amount"),
            "payment_reference": (data or {}).get("payment_reference"),
            "payment_status": (data or {}).get("payment_status"),
            "wallet_note": (data or {}).get("wallet_note"),
            "payment_date": (data or {}).get("payment_date"),
            "tee_date": (data or {}).get("tee_date"),
            "tee_time": (data or {}).get("tee_time"),
            "time_slot": (data or {}).get("time_slot"),
            "qr_code": (data or {}).get("qr_code"),
            "plan_name": (data or {}).get("plan_name"),
            "membership_status": (data or {}).get("membership_status"),
            "amount": (data or {}).get("amount"),
            "end_date": (data or {}).get("end_date"),
            "days_left": (data or {}).get("days_left"),
            "auto_renewal_label": (data or {}).get("auto_renewal_label"),
            "credited_by": (data or {}).get("credited_by"),
            "credited_by_email": (data or {}).get("credited_by_email"),
            "caption": (data or {}).get("caption") or (data or {}).get("notes"),
            "new_balance": (data or {}).get("new_balance"),
            "payment_method": (data or {}).get("payment_method"),
            "admin_notification": (data or {}).get("admin_notification", False),
        }

        if notification_type == "payment_confirmed":
            sent = await email_sender.send_payment_confirmation_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
            # Send admin notification emails
            if sent:
                await self._send_admin_payment_notification(
                    notification_type=notification_type,
                    template_variables=template_variables,
                    user_email=email,
                    user_name=recipient_name,
                )
        elif notification_type == "round_invitation":
            sent = await email_sender.send_round_invitation_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
        elif notification_type == "membership_activated":
            sent = await email_sender.send_membership_activated_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
            # Send admin notification emails
            if sent:
                await self._send_admin_payment_notification(
                    notification_type=notification_type,
                    template_variables=template_variables,
                    user_email=email,
                    user_name=recipient_name,
                )
        elif notification_type == "membership_expiry_reminder":
            sent = await email_sender.send_membership_expiry_reminder_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
        elif notification_type == "tee_time_payment_success":
            sent = await email_sender.send_tee_time_payment_success_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
            # Send admin notification emails
            if sent:
                await self._send_admin_payment_notification(
                    notification_type=notification_type,
                    template_variables=template_variables,
                    user_email=email,
                    user_name=recipient_name,
                )
        elif notification_type == "tee_time_reminder":
            sent = await email_sender.send_tee_time_reminder(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
        elif notification_type == "tee_time_payment_failed":
            sent = await email_sender.send_tee_time_payment_failed_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
            # Send admin notification emails
            if sent:
                await self._send_admin_payment_notification(
                    notification_type=notification_type,
                    template_variables=template_variables,
                    user_email=email,
                    user_name=recipient_name,
                )
        elif notification_type == "membership_payment_pending":
            sent = await email_sender.send_notification_email(
                recipient_email=email,
                recipient_name=recipient_name,
                subject="Membership Payment Pending",
                message=f"Your membership payment of {template_variables.get('payment_amount', 'N/A')} is being processed.",
                template_variables=template_variables,
            )
            # Send admin notification emails
            if sent:
                await self._send_admin_payment_notification(
                    notification_type=notification_type,
                    template_variables=template_variables,
                    user_email=email,
                    user_name=recipient_name,
                )
        elif notification_type == "wallet_credit":
            sent = await email_sender.send_wallet_credit_receipt_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
        elif notification_type == "wallet_deposit":
            sent = await email_sender.send_wallet_deposit_receipt_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables=template_variables,
                use_template_file=True,
            )
        else:
            sent = await email_sender.send_notification_email(

                recipient_email=email,

                recipient_name=recipient_name,

                subject=title,

                message=message,

                template_variables=data or {},

                action_url=action_url,

            )



        await self._record_delivery(
            account_id=user_id,
            notification_id=notification_id,
            channel="email",
            provider="zeptomail",
            status="sent" if sent else "failed",
            payload={"title": title, "message": message, "data": data or {}},
            error_message=None if sent else "Email provider rejected request",
        )


    async def _send_single_admin_payment_email(
        self,
        admin_email: str,
        user_email: str,
        user_name: str,
        notification_type: str,
        template_variables: Dict[str, Any],
    ) -> bool:
        """
        Send a single admin payment notification email.
        Returns True if sent successfully, False otherwise.
        """
        if not admin_email or admin_email == user_email:
            return False

        admin_template_variables = {
            **template_variables,
            "admin_notification": True,
            "user_email": user_email,
            "user_name": user_name,
            "notification_type_label": notification_type.replace("_", " ").title(),
        }

        try:
            if notification_type == "wallet_credit":
                admin_template_variables = {
                    **template_variables,
                    "admin_notification": True,
                    "user_email": user_email,
                    "user_name": user_name,
                }
                sent = await email_sender.send_wallet_credit_receipt_email(
                    recipient_email=admin_email,
                    recipient_name="Admin",
                    template_variables=admin_template_variables,
                    use_template_file=True,
                )
            else:
                sent = await email_sender.send_admin_payment_notification_email(
                    recipient_email=admin_email,
                    recipient_name="Admin",
                    template_variables=admin_template_variables,
                    use_template_file=True,
                )
        except Exception as e:
            logger.error(
                f"Exception sending admin payment notification to {admin_email}: {e}"
            )
            return False

        logger.info(
            f"Admin payment notification email sent to {admin_email}: {notification_type} sent={sent}"
        )
        return sent

    async def _send_admin_payment_notification(
        self,
        notification_type: str,
        template_variables: Dict[str, Any],
        user_email: str,
        user_name: str,
        extra_admin_emails: Optional[List[str]] = None,
    ) -> None:
        """
        Send payment notification emails to admin email addresses configured in settings,
        plus any extra admin email addresses supplied explicitly (e.g. the admin who
        recorded a payment). Uses asyncio.gather for parallel sending.
        """
        try:
            admin_emails = (await settings_service.get_payment_notification_emails()) or []
        except Exception as e:
            logger.error(f"Failed to get admin payment notification emails: {e}")
            return

        for extra in extra_admin_emails or []:
            extra_norm = (extra or "").strip().lower()
            if extra_norm and extra_norm not in {e.lower() for e in admin_emails}:
                admin_emails.append(extra)

        if not admin_emails:
            return

        tasks = [
            self._send_single_admin_payment_email(
                admin_email=admin_email,
                user_email=user_email,
                user_name=user_name,
                notification_type=notification_type,
                template_variables=template_variables,
            )
            for admin_email in admin_emails
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(
                    f"Failed to send admin payment notification to {admin_emails[i]}: {result}"
                )


    async def publish_round_notification(

        self,

        round_id: str,

        notification_type: str,

        title: str,

        message: str,

        data: Optional[Dict[str, Any]] = None,

        use_redis: bool = True,

    ):

        """
        Publish a notification to all participants of a round.
        """

                                                         

        serialized_data = self._serialize_data(data) if data else {}



        notification = {

            "type": "notification",

            "notification_type": notification_type,

            "title": title,

            "message": message,

            "data": serialized_data,

            "timestamp": datetime.utcnow().isoformat(),

            "round_id": str(round_id),                               

        }



        await manager.broadcast_to_channel(

            json.dumps(notification), f"round:{round_id}"

        )



        if use_redis:

            await self.redis_pubsub.publish_round_notification(

                round_id, notification

            )



        logger.info(

            f"Published notification to round {round_id}: {notification_type}"

        )



    async def publish_connection_notification(

        self,

        user_id: str,

        notification_type: str,

        title: str,

        message: str,

        data: Optional[Dict[str, Any]] = None,

        use_redis: bool = True,

    ):

        """
        Publish a connection-related notification.
        """

                                                         

        serialized_data = self._serialize_data(data) if data else {}



        notification = {

            "type": "notification",

            "notification_type": notification_type,

            "title": title,

            "message": message,

            "data": serialized_data,

            "timestamp": datetime.utcnow().isoformat(),

            "user_id": str(user_id),                              

        }



        await manager.broadcast_to_channel(

            json.dumps(notification), f"connections:{user_id}"

        )



        if use_redis:

            await self.redis_pubsub.publish_connection_notification(

                user_id, notification

            )



        logger.info(

            f"Published connection notification to user {user_id}: {notification_type}"

        )



    async def publish_global_notification(

        self,

        notification_type: str,

        title: str,

        message: str,

        data: Optional[Dict[str, Any]] = None,

        use_redis: bool = True,

    ):

        """
        Publish a global notification to all connected users.
        """

                                                         

        serialized_data = self._serialize_data(data) if data else {}



        notification = {

            "type": "notification",

            "notification_type": notification_type,

            "title": title,

            "message": message,

            "data": serialized_data,

            "timestamp": datetime.utcnow().isoformat(),

        }



        await manager.broadcast_to_all(json.dumps(notification))



        if use_redis:

            await self.redis_pubsub.publish_global_notification(notification)



        logger.info(f"Published global notification: {notification_type}")

    async def get_broadcast_audience(
        self, account_types: Optional[List[str]] = None
    ) -> int:
        """Accurate recipient count for the given targeting -- same WHERE
        clause broadcast_club_news sends with, so the admin preview before
        sending always matches what actually goes out."""
        if account_types:
            rows = await self.db.select(
                """
                SELECT id FROM accounts
                WHERE is_active = true AND COALESCE(is_guest, false) = false
                AND account_type = ANY($1::text[])
                """,
                (account_types,),
            )
        else:
            rows = await self.db.select(
                "SELECT id FROM accounts WHERE is_active = true AND COALESCE(is_guest, false) = false"
            )
        return len(rows or [])

    async def broadcast_club_news(
        self,
        title: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        account_types: Optional[List[str]] = None,
        action_url: Optional[str] = None,
        send_push: bool = True,
        send_email: bool = False,
        created_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send a "club news & offers" notification to every active account, or
        a targeted subset of account types -- persisted per-user (so it shows
        in their in-app notifications list and respects their own push/email
        settings) rather than the websocket-only, unpersisted
        `publish_global_notification` above, which only reaches whoever
        happens to be connected at the moment it's sent and never appears in
        `GET /notifications/` afterward.

        Also records one row in `broadcasts` -- a single "this is what was
        sent, to how many, by whom" record, since the per-recipient
        `notifications` rows have no way to be grouped back into the
        campaign that created them. Returns that record plus the recipient
        count.
        """
        if account_types:
            rows = await self.db.select(
                """
                SELECT id FROM accounts
                WHERE is_active = true AND COALESCE(is_guest, false) = false
                AND account_type = ANY($1::text[])
                """,
                (account_types,),
            )
        else:
            rows = await self.db.select(
                "SELECT id FROM accounts WHERE is_active = true AND COALESCE(is_guest, false) = false"
            )
        account_ids = [str(r["id"]) for r in rows or []]
        for account_id in account_ids:
            await self.publish_user_notification(
                user_id=account_id,
                notification_type="club_news",
                title=title,
                message=message,
                data=data,
                action_url=action_url,
                send_push=send_push,
                send_email=send_email,
            )

        broadcast_rows = await self.db.select(
            """
            INSERT INTO broadcasts
                (title, message, action_url, account_types, send_push, send_email, recipient_count, created_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            RETURNING *
            """,
            (
                title,
                message,
                action_url,
                json.dumps(account_types) if account_types else None,
                send_push,
                send_email,
                len(account_ids),
                created_by,
            ),
        )
        logger.info(f"Broadcast club_news to {len(account_ids)} accounts")
        return dict(broadcast_rows[0])

    async def list_broadcasts(self, page: int = 1, page_size: int = 20) -> Dict[str, Any]:
        """Broadcast send history, newest first, for the admin console."""
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        offset = (page - 1) * page_size
        rows = await self.db.select(
            """
            SELECT b.*, a.first_name, a.last_name, a.email AS created_by_email
            FROM broadcasts b
            LEFT JOIN accounts a ON a.id = b.created_by
            ORDER BY b.created_at DESC
            LIMIT $1 OFFSET $2
            """,
            (page_size, offset),
        )
        total_rows = await self.db.select("SELECT COUNT(*) AS total FROM broadcasts")
        total = int(total_rows[0]["total"]) if total_rows else 0
        return {
            "data": [dict(r) for r in rows],
            "meta": {"page": page, "page_size": page_size, "total": total},
        }

    async def notify_round_invitation(

        self, user_id: str, round_id: str, round_name: str, inviter_name: str

    ):

        """
        Notify user about a round invitation.
        """

        await self.publish_user_notification(

            user_id=user_id,

            notification_type="round_invitation",

            title="Round Invitation",

            message=f"{inviter_name} invited you to join '{round_name}'",

            data={

                "round_id": round_id,

                "round_name": round_name,

                "inviter_name": inviter_name,

                "action_required": True,

            },

            is_action_required=True,

            action_url=f"/rounds/{round_id}",

            send_email=True,

            idempotency_key=f"round_invitation:{round_id}",

        )



    async def notify_round_update(

        self, round_id: str, round_name: str, update_type: str, message: str

    ):

        """
        Notify round participants about updates.
        """

        await self.publish_round_notification(

            round_id=round_id,

            notification_type="round_update",

            title=f"Round Update: {round_name}",

            message=message,

            data={

                "round_id": round_id,

                "round_name": round_name,

                "update_type": update_type,

            },

        )



    async def notify_connection_request(

        self, user_id: str, requester_name: str

    ):

        """
        Notify user about a connection request.
        """

        await self.publish_user_notification(

            user_id=user_id,

            notification_type="connection_request",

            title="New Connection Request",

            message=f"{requester_name} wants to connect with you",

            data={"requester_name": requester_name, "action_required": True},

            idempotency_key=f"connection_request:{requester_name}",

        )



    async def notify_connection_accepted(

        self, user_id: str, accepter_name: str

    ):

        """
        Notify user that their connection request was accepted.
        """

        await self.publish_user_notification(

            user_id=user_id,

            notification_type="connection_accepted",

            title="Connection Accepted",

            message=f"{accepter_name} accepted your connection request",

            data={"accepter_name": accepter_name},

            idempotency_key=f"connection_accepted:{accepter_name}",

        )



    async def notify_score_update(

        self,

        round_id: str,

        round_name: str,

        player_name: str,

        hole_number: int,

        score: int,

    ):

        """
        Notify round participants about score updates.
        """

        await self.publish_round_notification(

            round_id=round_id,

            notification_type="score_update",

            title=f"Score Update: {round_name}",

            message=f"{player_name} scored {score} on hole {hole_number}",

            data={

                "round_id": round_id,

                "round_name": round_name,

                "player_name": player_name,

                "hole_number": hole_number,

                "score": score,

            },

        )



    async def notify_round_completed(

        self,
        round_id: str,
        round_name: str,
        winner_name: Optional[str] = None,
        participant_account_ids: Optional[List[str]] = None,

    ):

        """
        Notify round participants that the round is completed.
        """

        message = f"Round '{round_name}' has been completed"

        if winner_name:

            message += f". Winner: {winner_name}"



        await self.publish_round_notification(

            round_id=round_id,

            notification_type="round_completed",

            title=f"Round Completed: {round_name}",

            message=message,

            data={

                "round_id": round_id,

                "round_name": round_name,

                "winner_name": winner_name,

            },

        )

        # publish_round_notification above only reaches clients live-subscribed
        # to this round's websocket channel — most players have long since
        # left the live-scoring screen by the time a round wraps up, so push
        # each participant individually too (this is what actually shows up
        # as a notification after the fact).
        for account_id in participant_account_ids or []:
            try:
                await self.publish_user_notification(
                    user_id=account_id,
                    notification_type="round_completed",
                    title="Round Completed",
                    message=message,
                    data={
                        "round_id": round_id,
                        "round_name": round_name,
                        "winner_name": winner_name,
                    },
                    action_url=f"/rounds/{round_id}",
                    idempotency_key=f"round_completed:{round_id}:{account_id}",
                )
            except Exception as e:
                logger.error(
                    f"Failed to send round completed notification to {account_id}: {e}"
                )

    async def notify_live_score_broadcast(
        self,
        round_id: str,
        round_name: str,
        standings: List[Dict[str, Any]],
        audience_account_ids: List[str],
        idempotency_ttl_seconds: int = 600,
    ) -> Dict[str, Any]:
        """
        Fan a live-score update for an ongoing round out to a set of users
        (e.g. a club's members or all accounts). Composes the message from the
        current leaderboard snapshot and pushes via publish_user_notification so
        each recipient is governed by their own notification settings.

        Throttled with a per-round idempotency key so the periodic worker only
        produces one push per cadence (not one per score entry).
        """
        title = f"Live: {round_name or 'Round in progress'}"
        data = {"round_id": str(round_id), "round_name": round_name}

        if standings:
            leader = standings[0]
            leader_score = int(leader.get("gross") or 0)
            leader_to_par = int((leader.get("gross") or 0) - (leader.get("par_played") or 0))
            thru = int(leader.get("thru") or 0)
            par_label = "E" if leader_to_par == 0 else (
                f"+{leader_to_par}" if leader_to_par > 0 else str(leader_to_par)
            )
            data["leader_name"] = leader.get("name")
            data["leader_score"] = leader_score
            data["leader_to_par"] = leader_to_par
            data["thru"] = thru
            message = (
                f"{leader.get('name') or 'Leader'} leads at {leader_score} "
                f"({par_label}) through {thru}"
            )
        else:
            message = "No scores recorded yet."

        sent = 0
        failed = 0
        skipped = 0
        for account_id in audience_account_ids:
            try:
                await self.publish_user_notification(
                    user_id=account_id,
                    notification_type="live_score",
                    title=title,
                    message=message,
                    data=data,
                    action_url=f"/rounds/{round_id}",
                    idempotency_key=f"live_score:{round_id}",
                    idempotency_ttl_seconds=idempotency_ttl_seconds,
                )
                sent += 1
            except Exception as exc:
                failed += 1
                logger.warning(
                    f"Failed live_score notification for account {account_id} "
                    f"on round {round_id}: {exc}"
                )

        logger.info(
            f"live_score broadcast round={round_id} sent={sent} failed={failed} "
            f"targets={len(audience_account_ids)}"
        )
        return {"round_id": round_id, "sent": sent, "failed": failed, "skipped": skipped}

    async def notify_tournament_live_score(
        self,
        tournament_id: str,
        tournament_name: str,
        round_number: Optional[int],
        scoreboard: Dict[str, Any],
        audience_account_ids: List[str],
        idempotency_ttl_seconds: int = 900,
    ) -> Dict[str, Any]:
        """
        Tell players in a tournament that the live standings moved.

        Composed from the same scoreboard snapshot the big screen shows, and
        pushed through publish_user_notification so each recipient is governed
        by their own notification settings. Tapping it opens the livescore for
        that tournament (scoped to the round, when named) — see the mobile
        `tournament_live_score` route in
        apps/mobile/src/lib/notification-routes.ts.

        Throttled with a per-tournament+round idempotency key so a flurry of
        score entries produces one push per cadence, not one per save.
        """
        entries = scoreboard.get("entries") or []
        # Only players with a posted card are ranked; the rest trail the field.
        scored = [e for e in entries if e.get("has_score")]

        data: Dict[str, Any] = {
            "tournament_id": str(tournament_id),
            "tournament_name": tournament_name or "Tournament",
        }
        if round_number is not None:
            data["round_number"] = int(round_number)

        if scored:
            leader = scored[0]
            leader_player = leader.get("player") or {}
            leader_name = (
                leader_player.get("display_name")
                or " ".join(
                    part
                    for part in (
                        str(leader_player.get("first_name") or "").strip(),
                        str(leader_player.get("last_name") or "").strip(),
                    )
                    if part
                )
                or leader_player.get("username")
                or "Leader"
            )
            par_label = leader.get("to_par_label")
            thru = leader.get("thru")
            data["leader_name"] = leader_name
            data["leader_to_par"] = leader.get("to_par")
            data["leader_to_par_label"] = par_label
            data["thru"] = thru

            bits = [f"{leader_name} leads"]
            if par_label:
                bits.append(f"at {par_label}")
            if thru not in (None, ""):
                bits.append(f"thru {thru}")
            message = " ".join(bits) + "."
        else:
            message = "Standings are now open — no scores posted yet."

        scope = (
            f"{tournament_id}:{round_number}"
            if round_number is not None
            else str(tournament_id)
        )

        sent = 0
        failed = 0
        # A few dozen at a time: a few thousand golfers one by one would take minutes.
        gate = asyncio.Semaphore(25)

        async def _send(account_id: str) -> bool:
            async with gate:
                try:
                    await self.publish_user_notification(
                        user_id=account_id,
                        notification_type="tournament_live_score",
                        title=f"Live: {tournament_name or 'Tournament'}",
                        message=message,
                        data=data,
                        action_url=f"/tournaments/{tournament_id}/scoreboard/",
                        idempotency_key=f"tournament_live_score:{scope}",
                        idempotency_ttl_seconds=idempotency_ttl_seconds,
                    )
                    return True
                except Exception as exc:
                    logger.warning(
                        f"Failed tournament_live_score notification for account {account_id} "
                        f"on tournament {tournament_id}: {exc}"
                    )
                    return False

        outcomes = await asyncio.gather(*(_send(a) for a in audience_account_ids))
        sent = sum(1 for ok in outcomes if ok)
        failed = len(outcomes) - sent

        logger.info(
            f"tournament_live_score broadcast tournament={tournament_id} "
            f"round={round_number} sent={sent} failed={failed} "
            f"targets={len(audience_account_ids)}"
        )
        return {"tournament_id": str(tournament_id), "sent": sent, "failed": failed}

    async def notify_tournament_assignment(
        self,
        account_id: str,
        tournament_id: str,
        tournament_name: str,
        registration_role: str,
        registration_status: str,
        venue_name: Optional[str] = None,
        course_name: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        marshal_names: Optional[List[str]] = None,
        round_number: Optional[int] = None,
        assigned_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Tell someone they've been added to or assigned on a tournament.

        Covers both audience sides the app cares about: a player added to a
        tournament, and a marshal/official given a scoring scope. The payload
        carries the venue, the window and the roster of marshals so the mobile
        card can render "where and who" without a second round trip, and so the
        tap can deep-link straight to the tournament.
        """
        safe_name = tournament_name or "Tournament"
        role = (registration_role or "player").strip().lower()
        where = course_name or venue_name or "Venue to be confirmed"

        if role == "marshal":
            title = f"Marshal duty: {safe_name}"
        elif role == "official":
            title = f"Official assignment: {safe_name}"
        elif registration_status == "confirmed":
            title = f"You're in: {safe_name}"
        else:
            title = f"Invited: {safe_name}"

        bits = [f"You have been added to {safe_name} as {role}."]
        if registration_status and registration_status != "confirmed":
            bits.append("Awaiting approval.")
        # Always name the venue — a player needs to know where before approval
        # too — and fall back to a placeholder rather than saying "Play at None".
        bits.append(f"{'Play at' if registration_status == 'confirmed' else 'Venue'} {where}.")
        if start_date:
            window = f"{start_date}" + (f" to {end_date}" if end_date and end_date != start_date else "")
            bits.append(window)
        if round_number:
            bits.append(f"Round {round_number}.")
        # Everyone gets the marshal roster, not just staff: knowing who is on the
        # course is the whole point for a player, and it lets a marshal see the
        # rest of the team.
        names = [m for m in (marshal_names or []) if m]
        if names:
            bits.append(("Marshal" if len(names) == 1 else "Marshals") + ": " + ", ".join(names) + ".")

        data: Dict[str, Any] = {
            "tournament_id": str(tournament_id),
            "tournament_name": safe_name,
            "registration_role": role,
            "registration_status": registration_status or "confirmed",
            "venue_name": venue_name,
            "course_name": course_name,
            "start_date": start_date,
            "end_date": end_date,
            "marshal_names": list(marshal_names or []),
        }
        if round_number is not None:
            data["round_number"] = int(round_number)

        try:
            await self.publish_user_notification(
                user_id=account_id,
                notification_type="tournament_assignment",
                title=title,
                message=" ".join(bits),
                data=data,
                action_url=f"/tournaments/{tournament_id}",
                send_email=False,
                idempotency_key=f"tournament_assignment:{tournament_id}:{account_id}:{role}",
                idempotency_ttl_seconds=3600,
            )
            return {"account_id": str(account_id), "sent": 1}
        except Exception as exc:
            logger.warning(
                f"Failed tournament_assignment notification for account {account_id} "
                f"on tournament {tournament_id}: {exc}"
            )
            return {"account_id": str(account_id), "sent": 0}

    async def notify_tee_time_booking(

        self,

        user_id: str,

        tee_time_id: str,

        course_name: str,

        tee_date: str,

        tee_time: str,

    ):

        """
        Notify user about tee time booking confirmation.
        """

        await self.publish_user_notification(

            user_id=user_id,

            notification_type="tee_time_booking",

            title="Tee Time Booked",

            message=f"Your tee time at {course_name} on {tee_date} at {tee_time} has been confirmed",

            data={

                "tee_time_id": tee_time_id,

                "course_name": course_name,

                "tee_date": tee_date,

                "tee_time": tee_time,

            },

        )



    async def notify_system_maintenance(

        self, message: str, scheduled_time: Optional[str] = None

    ):

        """
        Notify all users about system maintenance.
        """

        title = "System Maintenance"

        if scheduled_time:

            title += f" - {scheduled_time}"



        await self.publish_global_notification(

            notification_type="system_maintenance",

            title=title,

            message=message,

            data={"scheduled_time": scheduled_time, "maintenance": True},

        )

    async def notify_tee_time_update(

        self,

        tee_time_id: str,

        current_players: int,

        is_available: bool,

        max_players: int,

    ):

        """
        Notify subscribers about a tee time update (e.g. slots changed).
        """

        notification = {

            "type": "tee_time_update",

            "tee_time_id": tee_time_id,

            "current_players": current_players,

            "max_players": max_players,

            "is_available": is_available,

            "timestamp": datetime.utcnow().isoformat(),

        }



                                          

        await manager.broadcast_to_channel(json.dumps(notification), "tee_times")

        

                                                

        await self.redis_pubsub.publish_message("tee_times", notification)



        logger.info(f"Broadcasted tee time update for {tee_time_id}")



notification_service = NotificationService()
