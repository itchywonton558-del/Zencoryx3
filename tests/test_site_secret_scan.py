import unittest

from tools.check_site import has_private_key_pem


_BEGIN_PRIVATE_KEY = "-----BEGIN" + " PRIVATE KEY-----"
_END_PRIVATE_KEY = "-----END" + " PRIVATE KEY-----"


class SiteSecretScanTests(unittest.TestCase):
    def test_header_reference_is_not_mistaken_for_key_material(self):
        self.assertFalse(has_private_key_pem(f"The loader accepts {_BEGIN_PRIVATE_KEY} PEMs."))

    def test_complete_private_key_pem_block_is_detected(self):
        body = "A" * 64  # Base64-shaped placeholder; no key material is embedded.
        pem = f"{_BEGIN_PRIVATE_KEY}\n{body}\n{_END_PRIVATE_KEY}\n"
        self.assertTrue(has_private_key_pem(pem))

    def test_mismatched_end_label_is_not_a_complete_block(self):
        body = "A" * 64
        pem = f"{_BEGIN_PRIVATE_KEY}\n{body}\n-----END RSA PRIVATE KEY-----"
        self.assertFalse(has_private_key_pem(pem))


if __name__ == "__main__":
    unittest.main()
