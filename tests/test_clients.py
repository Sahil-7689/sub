import unittest
from unittest.mock import patch, MagicMock
import requests
from src.clients.ocean_client import OceanClient
from src.clients.prospeo_client import ProspeoClient
from src.clients.eazyreach_client import EazyreachClient
from src.clients.brevo_client import BrevoClient

class TestClients(unittest.TestCase):

    @patch("requests.post")
    def test_ocean_client_find_lookalikes(self, mock_post):
        # Mock Response from Ocean.io API
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "companies": [
                {
                    "name": "Lookalike Corp",
                    "domain": "lookalike.com",
                    "industry": "Software",
                    "employeeCount": 150
                },
                {
                    "name": "Seed Corp",
                    "domain": "seed.com",  # Should be filtered out as it matches the seed
                    "industry": "Software",
                    "employeeCount": 500
                }
            ]
        }
        mock_post.return_value = mock_response

        client = OceanClient(api_key="test_key", api_url="https://api.ocean.io/v2/search/companies")
        results = client.find_lookalikes(seed_domain="seed.com")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].name, "Lookalike Corp")
        self.assertEqual(results[0].domain, "lookalike.com")
        self.assertEqual(results[0].employee_count, 150)

    @patch("requests.post")
    def test_prospeo_client_find_decision_makers(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "results": [
                {
                    "first_name": "John",
                    "last_name": "Doe",
                    "current_job_title": "Founder & CEO",
                    "linkedin_url": "linkedin.com/in/johndoe"
                },
                {
                    "first_name": "Jane",
                    "last_name": "Smith",
                    "current_job_title": "HR Manager",  # Not a target title, should be filtered out
                    "linkedin_url": "linkedin.com/in/janesmith"
                }
            ]
        }
        mock_post.return_value = mock_response

        client = ProspeoClient(api_key="test_key", api_url="https://api.prospeo.io/search-person")
        results = client.find_decision_makers(domain="lookalike.com")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].full_name, "John Doe")
        self.assertEqual(results[0].job_title, "Founder & CEO")
        self.assertEqual(results[0].linkedin_url, "https://linkedin.com/in/johndoe")

    @patch("requests.post")
    def test_eazyreach_client_resolve_email(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {
                "work_email": "john@lookalike.com",
                "confidence_score": 0.92,
                "status": "verified"
            }
        }
        mock_post.return_value = mock_response

        client = EazyreachClient(api_key="test_key", api_url="https://api.eazyreach.app/v1/enrich")
        email, score = client.resolve_email(linkedin_url="https://linkedin.com/in/johndoe")

        self.assertEqual(email, "john@lookalike.com")
        self.assertEqual(score, 0.92)

    @patch("requests.post")
    def test_prospeo_client_resolve_email(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "error": False,
            "person": {
                "email": "john@lookalike.com",
                "email_status": "verified"
            }
        }
        mock_post.return_value = mock_response

        client = ProspeoClient(
            api_key="test_key",
            api_url="https://api.prospeo.io/search-person",
            enrich_api_url="https://api.prospeo.io/enrich-person"
        )
        email, score = client.resolve_email(linkedin_url="https://linkedin.com/in/johndoe")

        self.assertEqual(email, "john@lookalike.com")
        self.assertEqual(score, 1.0)

    @patch("requests.post")
    def test_prospeo_client_resolve_email_dict_format(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "error": False,
            "person": {
                "email": {
                    "email": "john_dict@lookalike.com",
                    "status": "VERIFIED"
                }
            }
        }
        mock_post.return_value = mock_response

        client = ProspeoClient(
            api_key="test_key",
            api_url="https://api.prospeo.io/search-person",
            enrich_api_url="https://api.prospeo.io/enrich-person"
        )
        email, score = client.resolve_email(linkedin_url="https://linkedin.com/in/johndoe")

        self.assertEqual(email, "john_dict@lookalike.com")
        self.assertEqual(score, 1.0)

    @patch("requests.post")
    def test_prospeo_client_resolve_email_not_found(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "error": False,
            "person": {
                "email": None,
                "email_status": "unknown"
            }
        }
        mock_post.return_value = mock_response

        client = ProspeoClient(
            api_key="test_key",
            api_url="https://api.prospeo.io/search-person",
            enrich_api_url="https://api.prospeo.io/enrich-person"
        )
        email, score = client.resolve_email(linkedin_url="https://linkedin.com/in/johndoe")

        self.assertIsNone(email)
        self.assertIsNone(score)

    @patch("requests.post")
    def test_brevo_client_send_email(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"messageId": "brevo-msg-12345"}
        mock_post.return_value = mock_response

        client = BrevoClient(
            api_key="test_key",
            sender_email="sender@company.com",
            sender_name="Sender",
            api_url="https://api.brevo.com/v3/smtp/email"
        )
        success = client.send_email(
            recipient_email="john@lookalike.com",
            recipient_name="John Doe",
            subject="Hello",
            html_content="<p>Hi</p>"
        )

        self.assertTrue(success)

if __name__ == "__main__":
    unittest.main()
