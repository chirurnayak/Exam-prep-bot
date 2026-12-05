import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from fastapi import Response

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base, get_db
from app.main import app
from app.models import PasswordResetToken, User
from app.routers.auth import _set_session_cookie
from app.security import _auth_attempt_lock, _auth_attempts, password_hasher


class AuthenticationApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        with _auth_attempt_lock:
            _auth_attempts.clear()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.TestSession = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def override_get_db():
            db = self.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    async def register(self, email="student@example.com"):
        return await self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Study Student",
                "email": email,
                "password": "Strong-Testing-123",
            },
        )

    async def test_vercel_origin_is_allowed_for_credentialed_api_requests(self):
        response = await self.client.options(
            "/api/auth/signin",
            headers={
                "Origin": "https://exam-prep-bot-rho.vercel.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "https://exam-prep-bot-rho.vercel.app",
        )
        self.assertEqual(response.headers["access-control-allow-credentials"], "true")
        self.assertIn("POST", response.headers["access-control-allow-methods"])

        rejected = await self.client.options(
            "/api/auth/signin",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertNotIn("access-control-allow-origin", rejected.headers)

    def test_production_session_cookie_supports_cross_origin_frontend(self):
        response = Response()
        with patch("app.routers.auth.SECURE_COOKIES", True):
            _set_session_cookie(response, "test-session-token", remember_me=False)

        cookie = response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("secure", cookie)
        self.assertIn("samesite=none", cookie)

    async def test_registration_signin_session_persistence_and_logout(self):
        registered = await self.register(" STUDENT@example.com ")
        self.assertEqual(registered.status_code, 201, registered.text)
        self.assertEqual(registered.json()["full_name"], "Study Student")
        self.assertNotIn("set-cookie", registered.headers)
        self.assertEqual((await self.client.get("/api/auth/me")).status_code, 401)

        db = self.TestSession()
        user = db.query(User).filter(User.email == "student@example.com").one()
        self.assertTrue(password_hasher.verify(user.password_hash, "Strong-Testing-123"))
        db.close()

        invalid = await self.client.post(
            "/api/auth/signin",
            json={"email": "student@example.com", "password": "Incorrect-Password"},
        )
        self.assertEqual(invalid.status_code, 401)

        signed_in = await self.client.post(
            "/api/auth/signin",
            json={
                "email": "student@example.com",
                "password": "Strong-Testing-123",
                "remember_me": False,
            },
        )
        self.assertEqual(signed_in.status_code, 200, signed_in.text)
        self.assertIn("httponly", signed_in.headers["set-cookie"].lower())
        self.assertNotIn("max-age", signed_in.headers["set-cookie"].lower())
        self.assertEqual((await self.client.get("/api/auth/me")).json()["full_name"], "Study Student")
        self.assertEqual((await self.client.get("/api/dashboard/stats")).status_code, 200)
        for endpoint in ("/api/chat/conversations", "/api/quizzes/", "/api/examinations/"):
            self.assertEqual((await self.client.get(endpoint)).status_code, 200, endpoint)

        signed_out = await self.client.post("/api/auth/signout")
        self.assertEqual(signed_out.status_code, 200)
        self.assertEqual((await self.client.get("/api/auth/me")).status_code, 401)
        self.assertEqual((await self.client.get("/api/dashboard/stats")).status_code, 401)
        for endpoint in ("/api/chat/conversations", "/api/quizzes/", "/api/examinations/"):
            self.assertEqual((await self.client.get(endpoint)).status_code, 401, endpoint)

        remembered = await self.client.post(
            "/api/auth/signin",
            json={"email": "student@example.com", "password": "Strong-Testing-123"},
        )
        self.assertEqual(remembered.status_code, 200)
        self.assertIn("max-age=604800", remembered.headers["set-cookie"].lower())
        self.assertEqual((await self.client.get("/api/auth/me")).status_code, 200)

    async def test_registration_validation_and_duplicate_email(self):
        too_short = await self.client.post(
            "/api/auth/signup",
            json={"full_name": "Student", "email": "short@example.com", "password": "short"},
        )
        self.assertEqual(too_short.status_code, 422)

        self.assertEqual((await self.register()).status_code, 201)
        duplicate = await self.register("STUDENT@example.com")
        self.assertEqual(duplicate.status_code, 409)

    async def test_password_reset_is_single_use_and_does_not_enumerate_accounts(self):
        self.assertEqual((await self.register()).status_code, 201)
        sent_tokens = []
        with patch.multiple(
            "app.routers.auth",
            SMTP_HOST="smtp.example.test",
            SMTP_PORT=587,
            SMTP_USERNAME="mailer",
            SMTP_PASSWORD="mail-secret",
            SMTP_FROM_EMAIL="noreply@example.test",
            FRONTEND_URL="https://study.example.test",
        ), patch(
            "app.routers.auth._email_reset_link",
            side_effect=lambda email, token: sent_tokens.append((email, token)),
        ):
            existing = await self.client.post(
                "/api/auth/forgot-password",
                json={"email": "student@example.com"},
            )
            unknown = await self.client.post(
                "/api/auth/forgot-password",
                json={"email": "nobody@example.com"},
            )

        self.assertEqual(existing.status_code, 202)
        self.assertEqual(unknown.status_code, 202)
        self.assertEqual(existing.json(), unknown.json())
        self.assertEqual(len(sent_tokens), 1)

        db = self.TestSession()
        stored_reset = db.query(PasswordResetToken).one()
        self.assertNotEqual(stored_reset.token_hash, sent_tokens[0][1])
        db.close()

        old_login = await self.client.post(
            "/api/auth/signin",
            json={"email": "student@example.com", "password": "Strong-Testing-123"},
        )
        self.assertEqual(old_login.status_code, 200)
        token = sent_tokens[0][1]
        reset = await self.client.post(
            "/api/auth/reset-password",
            json={"token": token, "password": "Even-Stronger-456"},
        )
        self.assertEqual(reset.status_code, 200, reset.text)
        self.assertEqual((await self.client.get("/api/auth/me")).status_code, 401)
        self.assertEqual(
            (
                await self.client.post(
                    "/api/auth/reset-password",
                    json={"token": token, "password": "Another-Password-789"},
                )
            ).status_code,
            400,
        )
        self.assertEqual(
            (
                await self.client.post(
                    "/api/auth/signin",
                    json={"email": "student@example.com", "password": "Strong-Testing-123"},
                )
            ).status_code,
            401,
        )
        self.assertEqual(
            (
                await self.client.post(
                    "/api/auth/signin",
                    json={"email": "student@example.com", "password": "Even-Stronger-456"},
                )
            ).status_code,
            200,
        )

    async def test_forgot_password_reports_missing_email_configuration(self):
        with patch.multiple(
            "app.routers.auth",
            SMTP_HOST="",
            SMTP_USERNAME="",
            SMTP_PASSWORD="",
            SMTP_FROM_EMAIL="",
        ):
            response = await self.client.post(
                "/api/auth/forgot-password",
                json={"email": "nobody@example.com"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("SMTP_HOST", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
