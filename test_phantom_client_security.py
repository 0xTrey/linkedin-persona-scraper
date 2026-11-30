import unittest
from unittest.mock import Mock, patch

import phantom_client


class PhantomResultUrlSecurityTests(unittest.TestCase):
    def test_relative_result_uses_expected_s3_host(self):
        response = Mock(status_code=200, text="post_url,post_date\n")
        with patch("phantom_client.requests.get", return_value=response) as get:
            phantom_client.download_csv("/bucket/result.csv")
        get.assert_called_once_with(
            "https://phantombuster.s3.amazonaws.com/bucket/result.csv",
            timeout=60,
            allow_redirects=False,
        )

    def test_rejects_untrusted_result_hosts_before_request(self):
        for url in (
            "http://127.0.0.1/admin",
            "https://169.254.169.254/latest/meta-data/",
            "https://attacker.example/result.csv",
            "https://user:pass@phantombuster.s3.amazonaws.com/result.csv",
        ):
            with self.subTest(url=url), patch("phantom_client.requests.get") as get:
                with self.assertRaises(phantom_client.PhantomError):
                    phantom_client.download_csv(url)
                get.assert_not_called()

    def test_rejects_redirects(self):
        response = Mock(status_code=302, headers={"Location": "http://127.0.0.1/"})
        with patch("phantom_client.requests.get", return_value=response) as get:
            with self.assertRaises(phantom_client.PhantomError):
                phantom_client.download_csv("https://phantombuster.s3.amazonaws.com/result.csv")
        get.assert_called_once_with(
            "https://phantombuster.s3.amazonaws.com/result.csv",
            timeout=60,
            allow_redirects=False,
        )


if __name__ == "__main__":
    unittest.main()
