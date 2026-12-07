from __future__ import annotations

import frappe
import pyotp
from frappe.tests import IntegrationTestCase
from frappe.twofactor import confirm_otp_token
from mobile_control.api.mobile_otp import cache_mobile_otp_data
from mobile_control.api.mobile_otp import generate_mobile_otp


class _LoginManager:
	"""What confirm_otp_token needs from the login manager."""

	def __init__(self, user: str) -> None:
		self.user = user

	def fail(self, message: str, user: str | None = None) -> None:
		raise frappe.AuthenticationError(message)


class TestMobileOtpCache(IntegrationTestCase):
	"""The OTP data cached by send_mobile_otp must be what verify_mobile_otp reads back
	(frappe.twofactor.confirm_otp_token uses frappe.cache.get_value)."""

	def setUp(self) -> None:
		self.user = "Administrator"
		self.token, self.secret = generate_mobile_otp(self.user)
		self.tmp_id = frappe.generate_hash(length=8)
		cache_mobile_otp_data(self.user, self.token, self.secret, self.tmp_id)

	def test_cached_for_verification(self) -> None:
		self.assertEqual(frappe.cache.get_value(self.tmp_id + "_usr", use_local_cache=False), self.user)
		self.assertEqual(
			frappe.cache.get_value(self.tmp_id + "_otp_secret", use_local_cache=False), self.secret
		)
		self.assertEqual(
			int(frappe.cache.get_value(self.tmp_id + "_token", use_local_cache=False)), self.token
		)

	def test_right_otp_verifies(self) -> None:
		otp = pyotp.HOTP(self.secret).at(self.token)
		self.assertTrue(confirm_otp_token(_LoginManager(self.user), otp=otp, tmp_id=self.tmp_id))

	def test_wrong_otp_fails(self) -> None:
		otp = pyotp.HOTP(self.secret).at(self.token)
		wrong = "000000" if otp != "000000" else "111111"
		with self.assertRaises(frappe.AuthenticationError):
			confirm_otp_token(_LoginManager(self.user), otp=wrong, tmp_id=self.tmp_id)
