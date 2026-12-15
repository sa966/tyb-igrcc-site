import hashlib
import mimetypes
import os
import shlex
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from decouple import config
from minio import Minio
from oguild.response import Error

from src import database, logger
from src.core.database import Database
from src.core.manager import BaseManager
from src.services.settings_service import settings_service


class MediaService:
    """
    MinIO-backed media service. Uploads objects to a bucket and returns metadata
    """

    def __init__(self, db: Database = database):
        self.manager = BaseManager(db)

        self.endpoint = config("MINIO_ENDPOINT")
        self.access_key = config("MINIO_ACCESS_KEY")
        self.secret_key = config("MINIO_SECRET_KEY")
        self.bucket = config("MINIO_BUCKET_NAME", default="media")
        self.secure = config("MINIO_SECURE", default=False, cast=bool)
        self.public_base_url = config("MINIO_PUBLIC_BASE_URL", default="")
        self.scheme = config(
            "MINIO_SCHEME", default=("https" if self.secure else "http")
        )
        self.host = config("MINIO_HOST", default="")
        self.port = config("MINIO_PORT", default="")
        self.malware_scan_enabled = config(
            "MALWARE_SCAN_ENABLED", default=False, cast=bool
        )
        self.malware_scan_command = config(
            "MALWARE_SCAN_COMMAND", default=""
        ).strip()
        self.malware_scan_timeout_seconds = config(
            "MALWARE_SCAN_TIMEOUT_SECONDS", default=30, cast=int
        )
        self.malware_scan_fail_closed = config(
            "MALWARE_SCAN_FAIL_CLOSED", default=True, cast=bool
        )

        self.client = Minio(
            self.endpoint,
            access_key=self.access_key,
            secret_key=self.secret_key,
            secure=self.secure,
        )
        self.storage_available = True
        try:
            self.ensure_bucket_exists(self.bucket)
        except Exception as e:
            self.storage_available = False
            logger.warning(
                f"Media storage not available during startup: {e}"
            )

    def ensure_bucket_exists(self, bucket_name: str):
        try:
            if not self.client.bucket_exists(bucket_name):
                self.client.make_bucket(bucket_name)

            if bucket_name in ("public", "membership"):
                import json

                policy = {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {"AWS": ["*"]},
                            "Action": ["s3:GetObject"],
                            "Resource": [f"arn:aws:s3:::{bucket_name}/*"],
                        }
                    ],
                }
                try:
                    self.client.set_bucket_policy(
                        bucket_name, json.dumps(policy)
                    )
                except Exception as policy_error:
                    logger.warning(
                        f"Failed to set bucket policy for {bucket_name}: {policy_error}"
                    )
        except Exception as e:
            logger.exception("Failed to ensure bucket exists")
            raise Error(e)

    def _generate_object_name(self, original_name: str) -> str:
        ext = os.path.splitext(original_name)[1] or ""
        return f"{uuid.uuid4().hex}{ext.lower()}"

    def _guess_mime(self, filename: str) -> str:
        return mimetypes.guess_type(filename)[0] or "application/octet-stream"

    def _detect_mime_from_signature(self, header: bytes) -> Optional[str]:
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if header.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if header.startswith(b"%PDF-"):
            return "application/pdf"
        if len(header) >= 12 and header[4:8] == b"ftyp":
            major = header[8:12]
            if major in {
                b"isom",
                b"iso2",
                b"avc1",
                b"mp41",
                b"mp42",
                b"M4V ",
                b"M4A ",
                b"qt  ",
            }:
                return "video/mp4"
        return None

    def _extract_object_name(self, file_url: str) -> str:
        return file_url.rsplit("/", 1)[-1]

    def _scan_for_malware(self, fileobj, original_name: str) -> None:
        """
        Optional malware scan hook.
        - Always blocks known EICAR test-string payloads.
        - When enabled, runs external scanner command against a temp file.
          Use MALWARE_SCAN_COMMAND with optional `{file}` placeholder.
        """
        eicar_marker = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
        try:
            fileobj.seek(0)
        except Exception:
            pass

        found_eicar = False
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=(Path(original_name).suffix or "")
        ) as tmp:
            tmp_path = tmp.name
            while True:
                chunk = fileobj.read(1024 * 1024)
                if not chunk:
                    break
                if eicar_marker in chunk:
                    found_eicar = True
                tmp.write(chunk)

        try:
            fileobj.seek(0)
        except Exception:
            pass

        try:
            if found_eicar:
                raise Error("Malware test signature detected in upload", 400)

            if not self.malware_scan_enabled:
                return

            if not self.malware_scan_command:
                raise Error("Malware scan is enabled but no scanner command is configured", 500)

            cmd_args = shlex.split(self.malware_scan_command)
            if "{file}" in cmd_args:
                cmd_args = [tmp_path if token == "{file}" else token for token in cmd_args]
            else:
                cmd_args.append(tmp_path)

            result = subprocess.run(
                cmd_args,
                capture_output=True,
                text=True,
                timeout=self.malware_scan_timeout_seconds,
                check=False,
            )

            if result.returncode == 0:
                return
            if result.returncode == 1:
                raise Error("Malware detected in upload", 400)

            scan_error = (
                f"Malware scan failed (exit {result.returncode}): "
                f"{(result.stderr or result.stdout or '').strip()}"
            )
            if self.malware_scan_fail_closed:
                raise Error(scan_error, 500)
            logger.warning(scan_error)
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    def _clean_url(self, url: str) -> str:
        """
        Clean internal ports from URLs while preserving service prefixes.
        Example: /s3:7101/ -> /s3/
        Example: http://tybgolf.com:7104/file.xls -> http://tybgolf.com/file.xls
        """
        if not url:
            return url

        import re
        from urllib.parse import urlparse

        # If strict internal port pattern matches path segments (like /s3:7101/)
        port_pattern = re.compile(r"/([a-zA-Z0-9_-]+):(\d+)(/|$)")

        # 1. Use public_base_url if available
        if self.public_base_url:
            base_url = self.public_base_url.rstrip("/")
            if port_pattern.search(base_url):
                base_url = port_pattern.sub(r"/\1\3", base_url)

            if url.startswith("http"):
                parsed = urlparse(url)
                # If it's the internal endpoint, replace hostname/port with base_url
                if parsed.hostname in ("s3", "minio") or ":" in parsed.netloc:
                    path = parsed.path
                    path = port_pattern.sub(r"/\1\3", path)

                    if parsed.hostname in ("s3", "minio"):
                        if f"/{parsed.hostname}" not in base_url and not path.startswith(
                            f"/{parsed.hostname}"
                        ):
                            path = f"/{parsed.hostname}{path}"

                    return (
                        f"{base_url}{path}"
                        + (f"?{parsed.query}" if parsed.query else "")
                    )
            
            url = port_pattern.sub(r"/\1\3", url)
            return url

        # 2. General cleaning for any URL (even without public_base_url set)
        
        # If the URL is absolute, check if the host is a public domain
        if url.startswith("http"):
            parsed = urlparse(url)
            host = parsed.hostname
            port = parsed.port
            
            is_public_domain = (
                host and 
                '.' in host and 
                not host.startswith('s3') and 
                not host.startswith('minio') and
                'localhost' not in host and
                '127.0.0.1' not in host
            )
            
            if is_public_domain and port:
                # Reconstruct URL without port
                new_netloc = host
                return parsed._replace(netloc=new_netloc).geturl()

        # Fallback to cleaning path segments
        if url.startswith("http"):
            parsed = urlparse(url)
            cleaned_path = port_pattern.sub(r"/\1\3", parsed.path)
            return parsed._replace(path=cleaned_path).geturl()

        url = port_pattern.sub(r"/\1\3", url)
        return url

    def _remove_object_by_url(self, file_url: str):
        try:
            object_name = self._extract_object_name(file_url)
            self.client.remove_object(self.bucket, object_name)
        except Exception as e:
            logger.warning(f"Failed to delete media object: {e}")

    def _build_public_object_url(self, bucket_name: str, object_name: str) -> str:
        if self.public_base_url:
            base_url = self.public_base_url.rstrip("/")
            if "/s3:" in base_url or "/minio:" in base_url:
                from urllib.parse import urlparse

                parsed = urlparse(base_url)
                base_url = f"{parsed.scheme}://{parsed.netloc}"
            return self._clean_url(f"{base_url}/{bucket_name}/{object_name}")

        if self.host:
            is_public_domain = (
                "." in self.host
                and not self.host.startswith("s3")
                and not self.host.startswith("minio")
                and "localhost" not in self.host
                and "127.0.0.1" not in self.host
            )
            scheme = self.scheme
            is_standard_port = (
                (scheme == "http" and self.port in ("80", ""))
                or (scheme == "https" and self.port in ("443", ""))
            )
            if is_public_domain or is_standard_port or not self.port:
                hostport = self.host
            else:
                hostport = f"{self.host}:{self.port}"
            return self._clean_url(f"{scheme}://{hostport}/{bucket_name}/{object_name}")

        scheme = "https" if self.secure else "http"
        return self._clean_url(f"{scheme}://{self.endpoint}/{bucket_name}/{object_name}")

    async def ensure_app_logo_uploaded(self) -> Optional[str]:
        """
        Upload app logo to public bucket with a deterministic object name.
        Idempotent in key/path: always writes the same object key to keep content current.
        Returns the public URL.
        """
        try:
            object_name = config("APP_LOGO_OBJECT_NAME", default="branding/app-logo.png")
            local_path = config("APP_LOGO_LOCAL_PATH", default="client/images/logo.png")
            bucket = "public"

            self.ensure_bucket_exists(bucket)

            logo_path = Path(local_path)
            if not logo_path.exists():
                logger.warning("App logo file not found at path: %s", logo_path)
                return None

            content_type = self._guess_mime(str(logo_path))
            size_bytes = logo_path.stat().st_size
            with logo_path.open("rb") as f:
                self.client.put_object(
                    bucket,
                    object_name,
                    data=f,
                    length=size_bytes,
                    part_size=10 * 1024 * 1024,
                    content_type=content_type,
                )

            return self._build_public_object_url(bucket, object_name)
        except Exception as e:
            logger.error("Failed to ensure app logo upload: %s", e)
            return None

    async def save_upload(
        self,
        file,
        original_name: str,
        alt_text: Optional[str] = None,
        caption: Optional[str] = None,
        *,
        save_to_db: bool = False,
        db: Optional[Database] = None,
        uploaded_by: Optional[str] = None,
        bucket_name: Optional[str] = None,
        skip_settings_validation: bool = False,
    ) -> Dict[str, Any]:
        effective_bucket = bucket_name or "public"
        self.ensure_bucket_exists(effective_bucket)

        mime_type = self._guess_mime(original_name)
        # SVG can carry script and is served from our own domain (/s3/).
        if mime_type == "image/svg+xml":
            raise Error("SVG files are not allowed", status_code=400)

        # Get file extension
        file_ext = os.path.splitext(original_name)[1].lower().lstrip('.')
        
        # Settings-based validation (can be skipped for internal uploads)
        if not skip_settings_validation:
            try:
                allowed_types = await settings_service.get_allowed_file_types()
                if file_ext and file_ext not in allowed_types:
                    raise Error(
                        f"File type '{file_ext}' is not allowed. Allowed types: {', '.join(allowed_types)}",
                        status_code=400
                    )
            except Error:
                raise
            except Exception as e:
                logger.warning(f"Could not validate file type against settings: {e}")

        media_type = (
            "photo"
            if mime_type.startswith("image/")
            else ("video" if mime_type.startswith("video/") else "document")
        )

        if media_type not in ("photo", "video", "document"):
            raise Error(
                "Can only upload images, videos, or documents", status_code=400
            )

        if media_type == "document" and not mime_type.startswith(
            "application/pdf"
        ):
            raise Error("Only PDF documents are allowed", status_code=400)

        fileobj = file.file
        try:
            fileobj.seek(0)
        except Exception:
            pass

        header = fileobj.read(32)
        detected_mime = self._detect_mime_from_signature(header)
        try:
            fileobj.seek(0)
        except Exception:
            pass

        hasher = hashlib.sha256()
        size_bytes = 0
        chunk_size = 1024 * 1024  # 1MB chunks

        while True:
            chunk = fileobj.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
            size_bytes += len(chunk)

        checksum = hasher.hexdigest()
        max_upload_mb = await settings_service.get_max_upload_size_mb()
        max_upload_bytes = int(max_upload_mb) * 1024 * 1024
        if size_bytes > max_upload_bytes:
            raise Error(
                f"File exceeds max upload size of {max_upload_mb}MB",
                status_code=400,
            )

        if detected_mime:
            if media_type == "document" and detected_mime != "application/pdf":
                raise Error("Only PDF documents are allowed", status_code=400)
            if media_type == "photo" and not detected_mime.startswith("image/"):
                raise Error("Invalid image file content", status_code=400)
            if media_type == "video" and not detected_mime.startswith("video/"):
                raise Error("Invalid video file content", status_code=400)
            mime_type = detected_mime

        self._scan_for_malware(fileobj, original_name)

        if save_to_db and db is not None:
            mgr = BaseManager(db) if db is not None else self.manager
            duplicate_filters = {"checksum": checksum}
            if uploaded_by:
                duplicate_filters["uploaded_by"] = uploaded_by

            existing = await mgr.get_data("media", filters=duplicate_filters)

            existing_entry = None
            if existing:
                if isinstance(existing, dict):
                    if "data" in existing:
                        if existing.get("data") and len(existing["data"]) > 0:
                            existing_entry = existing["data"][0]
                    else:
                        existing_entry = existing

            if existing_entry:
                update_data = {}
                if (
                    alt_text is not None
                    and existing_entry.get("alt_text") != alt_text
                ):
                    update_data["alt_text"] = alt_text
                if (
                    caption is not None
                    and existing_entry.get("caption") != caption
                ):
                    update_data["caption"] = caption
                if (
                    original_name
                    and existing_entry.get("file_name") != original_name
                ):
                    update_data["file_name"] = original_name

                if update_data:
                    media_id = existing_entry.get("id")
                    if media_id:
                        await mgr.update_data("media", media_id, update_data)
                        existing_entry.update(update_data)
                        updated_entry = await mgr.get_data(
                            "media", filters={"id": media_id}
                        )
                        if updated_entry:
                            if (
                                isinstance(updated_entry, dict)
                                and "data" not in updated_entry
                            ):
                                existing_entry = updated_entry
                            elif isinstance(
                                updated_entry, dict
                            ) and updated_entry.get("data"):
                                existing_entry = updated_entry["data"][0]

                return existing_entry

        try:
            fileobj.seek(0)
        except Exception as e:
            logger.warning(f"Failed to seek file back to beginning: {e}")
            raise Error("File read error", status_code=500)

        object_name = self._generate_object_name(original_name)

        self.client.put_object(
            effective_bucket,
            object_name,
            data=fileobj,
            length=size_bytes,
            part_size=10 * 1024 * 1024,
            content_type=mime_type,
        )

        if self.public_base_url:
            # Clean up the base URL - remove any internal paths (like /s3:7110)
            base_url = self.public_base_url.rstrip('/')
            # Remove any internal service paths that might have been incorrectly included
            # e.g., if base_url is "https://api.tybigrcc.ng/s3:7110", clean it to "https://api.tybigrcc.ng"
            if '/s3:' in base_url or '/minio:' in base_url:
                # Extract just the domain part
                from urllib.parse import urlparse
                parsed = urlparse(base_url)
                base_url = f"{parsed.scheme}://{parsed.netloc}"
                logger.warning(f"Cleaned public_base_url from {self.public_base_url} to {base_url}")
            file_url = f"{base_url}/{effective_bucket}/{object_name}"
        else:
            if self.host:
                # Detect if host is a public domain (has dots and not internal service name/IP)
                is_public_domain = (
                    '.' in self.host and 
                    not self.host.startswith('s3') and 
                    not self.host.startswith('minio') and
                    'localhost' not in self.host and
                    '127.0.0.1' not in self.host
                )
                
                # Check for standard ports based on scheme
                scheme = self.scheme
                is_standard_port = (
                    (scheme == "http" and self.port in ("80", "")) or
                    (scheme == "https" and self.port in ("443", ""))
                )

                # For public domains OR standard ports, don't include port
                # Also if no port is specified
                if is_public_domain or is_standard_port or not self.port:
                    hostport = self.host
                else:
                    hostport = f"{self.host}:{self.port}"
                    
                file_url = f"{scheme}://{hostport}/{effective_bucket}/{object_name}"
            else:
                scheme = "https" if self.secure else "http"
                file_url = f"{scheme}://{self.endpoint}/{effective_bucket}/{object_name}"

        # Apply final cleaning
        file_url = self._clean_url(file_url)

        meta = {
            "file_name": original_name,
            "file_url": file_url,
            "thumbnail_url": None,
            "alt_text": alt_text,
            "caption": caption,
            "media_type": media_type,
            "file_size_bytes": size_bytes,
            "file_format": (os.path.splitext(object_name)[1] or "").lstrip(
                "."
            )[:10],
            "mime_type": mime_type,
            "storage_provider": "minio",
            "checksum": checksum,
        }

        if not save_to_db:
            return meta

        if db is None:
            raise ValueError(
                "Database handle (db) is required when save_to_db=True"
            )

        payload = {
            **meta,
            "uploaded_by": uploaded_by,
        }
        mgr = BaseManager(db) if db is not None else self.manager
        created = await mgr.create_data("media", payload)
        return created if isinstance(created, dict) else created[0]

    async def save_uploads(
        self,
        files: list,
        *,
        alt_text: Optional[str] = None,
        caption: Optional[str] = None,
        save_to_db: bool = False,
        db: Optional[Database] = None,
        uploaded_by: Optional[str] = None,
        bucket_name: Optional[str] = None,
    ) -> list[Dict[str, Any]]:
        """
        Upload multiple files. Returns a list of metadata or DB rows if save_to_db=True.
        """
        results: list[Dict[str, Any]] = []
        for f in files:
            result = await self.save_upload(
                file=f,
                original_name=f.filename,
                alt_text=alt_text,
                caption=caption,
                save_to_db=save_to_db,
                db=db,
                uploaded_by=uploaded_by,
                bucket_name=bucket_name,
            )
            results.append(result)
        return results

    async def list_media(
        self, db: Database, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        mgr = BaseManager(db) if db is not None else self.manager
        return await mgr.get_data("media", filters=filters)

    async def get_media(self, db: Database, media_id: str) -> Dict[str, Any]:
        mgr = BaseManager(db) if db is not None else self.manager
        result = await mgr.get_data("media", filters={"id": media_id})
        return (
            result
            if isinstance(result, dict) and "data" not in result
            else (result["data"][0] if result and result.get("data") else {})
        )

    async def delete_media(self, db: Database, media_id: str) -> bool:
        row = await self.get_media(db, media_id)
        if row and row.get("file_url"):
            self._remove_object_by_url(row["file_url"])  # best-effort
        mgr = BaseManager(db) if db is not None else self.manager
        await mgr.delete_data("media", [media_id])
        return True

    def get_object(self, object_name: str, bucket_name: Optional[str] = None):
        """
        Get an object from MinIO storage.
        """
        effective_bucket = bucket_name or self.bucket
        try:
            return self.client.get_object(effective_bucket, object_name)
        except Exception as e:
            logger.error(
                f"Failed to get object {object_name} from bucket {effective_bucket}: {e}"
            )
            raise Error(f"Failed to retrieve file: {str(e)}", 404)

    def get_object_url(
        self, object_name: str, bucket_name: Optional[str] = None
    ) -> str:
        """
        Get a presigned URL for an object in MinIO storage.
        Checks if the object exists before generating the URL.
        """
        effective_bucket = bucket_name or self.bucket
        try:
            from datetime import timedelta

            # Check if object exists before generating presigned URL
            try:
                self.client.stat_object(effective_bucket, object_name)
            except Exception as stat_error:
                error_msg = str(stat_error)
                # Check if it's a NoSuchKey error (S3) or similar (MinIO)
                if "NoSuchKey" in error_msg or "does not exist" in error_msg.lower() or "not found" in error_msg.lower():
                    logger.error(
                        f"Object {object_name} does not exist in bucket {effective_bucket}"
                    )
                    raise Error(
                        f"File '{object_name}' not found in storage. Please ensure the file has been uploaded.",
                        404
                    )
                # Re-raise if it's a different error (permissions, etc.)
                raise

            url = self.client.presigned_get_object(
                effective_bucket, object_name, expires=timedelta(hours=1)
            )
            return self._clean_url(url)
        except Error:
            # Re-raise our custom Error
            raise
        except Exception as e:
            logger.error(
                f"Failed to generate presigned URL for {object_name}: {e}"
            )
            raise Error(f"Failed to generate download URL: {str(e)}", 500)


media_service = MediaService()
