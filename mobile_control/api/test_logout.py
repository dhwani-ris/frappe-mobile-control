from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase
from mobile_control.api.api_auth import logout
from mobile_control.api.helpers.refresh_token import create_refresh_token
from mobile_control.api.helpers.user_auth import ensure_api_credentials
from mobile_control.api.helpers.user_auth import generate_auth_token
from mobile_control.api.jwt_auth import decode_api_credentials

USER_EMAIL = "logout-device@example.com"


def _make_user() -> frappe.model.document.Document:
	if not frappe.db.exists("User", USER_EMAIL):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": USER_EMAIL,
				"first_name": "Logout",
				"send_welcome_email": 0,
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
	user = frappe.get_doc("User", USER_EMAIL)
	ensure_api_credentials(user)
	return frappe.get_doc("User", USER_EMAIL)


def _is_revoked(raw_token: str) -> bool:
	from mobile_control.api.helpers.refresh_token import hash_refresh_token

	return bool(
		frappe.db.get_value("Mobile Refresh Token", {"token_hash": hash_refresh_token(raw_token)}, "revoked")
	)


class TestLogout(IntegrationTestCase):
	def setUp(self) -> None:
		self.user = _make_user()
		self.phone_a_access = generate_auth_token(self.user)
		self.phone_a_refresh = create_refresh_token(self.user, device_id="phone-a")
		self.phone_b_access = generate_auth_token(self.user)
		self.phone_b_refresh = create_refresh_token(self.user, device_id="phone-b")
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(USER_EMAIL)

	def _set_single_device(self, value: int) -> None:
		frappe.db.set_single_value("Mobile Configuration", "single_device_login", value)

	def _current_secret(self) -> str | None:
		return frappe.get_doc("User", USER_EMAIL).get_password("api_secret", raise_exception=False)

	def test_logout_keeps_the_other_phone_signed_in(self) -> None:
		self._set_single_device(0)
		logout(refresh_token=self.phone_a_refresh)

		_, secret = decode_api_credentials(self.phone_b_access)
		self.assertEqual(secret, self._current_secret())
		self.assertFalse(_is_revoked(self.phone_b_refresh))

	def test_logout_revokes_only_the_callers_refresh_token(self) -> None:
		self._set_single_device(0)
		logout(refresh_token=self.phone_a_refresh)

		self.assertTrue(_is_revoked(self.phone_a_refresh))

	def test_logout_without_a_token_signs_no_other_device_out(self) -> None:
		self._set_single_device(0)
		logout()

		self.assertFalse(_is_revoked(self.phone_a_refresh))
		self.assertFalse(_is_revoked(self.phone_b_refresh))
		self.assertTrue(self._current_secret())

	def test_single_device_login_still_ends_every_session(self) -> None:
		self._set_single_device(1)
		self.addCleanup(self._set_single_device, 0)
		logout()

		self.assertTrue(_is_revoked(self.phone_a_refresh))
		self.assertTrue(_is_revoked(self.phone_b_refresh))
		self.assertFalse(self._current_secret())
