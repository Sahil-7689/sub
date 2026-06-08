import unittest
import os
import tempfile
from src.db import DatabaseManager
from src.pipeline.company_discovery import run_company_discovery

class TestPipeline(unittest.TestCase):

    def setUp(self):
        # Create a temporary file for the database to test actual disk operations
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.db = DatabaseManager(self.db_path)

    def tearDown(self):
        # Close and remove the temporary database file
        os.close(self.db_fd)
        os.unlink(self.db_path)

    def test_database_initialization(self):
        # Verify run creation
        run_id = self.db.get_or_create_run("stripe.com")
        self.assertGreater(run_id, 0)
        
        # Verify run retrieval returns same ID
        run_id_dup = self.db.get_or_create_run("stripe.com")
        self.assertEqual(run_id, run_id_dup)

    def test_save_companies_and_contacts(self):
        run_id = self.db.get_or_create_run("stripe.com")
        
        # Discovered Companies
        companies = [
            {"domain": "lookalike1.com", "name": "Lookalike 1", "industry": "Software", "employee_count": 100},
            {"domain": "lookalike2.com", "name": "Lookalike 2", "industry": "Finance", "employee_count": 200}
        ]
        
        saved_companies = self.db.save_companies(run_id, companies)
        self.assertEqual(saved_companies, 2)
        
        # Retrieve pending companies
        pending = self.db.get_pending_companies(run_id)
        self.assertEqual(len(pending), 2)
        
        # Save contacts for company 1
        company_id = pending[0]["id"]
        contacts = [
            {"full_name": "Alice Green", "job_title": "CTO", "linkedin_url": "linkedin.com/in/alice"},
            {"full_name": "Bob Blue", "job_title": "CEO", "linkedin_url": "linkedin.com/in/bob"}
        ]
        saved_contacts = self.db.save_contacts(company_id, contacts)
        self.assertEqual(saved_contacts, 2)
        
        # Update company status to processed
        self.db.update_company_status(company_id, "processed")
        pending_after = self.db.get_pending_companies(run_id)
        self.assertEqual(len(pending_after), 1)

    def test_email_resolution_and_summary(self):
        run_id = self.db.get_or_create_run("stripe.com")
        
        companies = [{"domain": "lookalike1.com", "name": "Lookalike 1", "industry": "Software"}]
        self.db.save_companies(run_id, companies)
        company = self.db.get_pending_companies(run_id)[0]
        
        contacts = [{"full_name": "Alice Green", "job_title": "CTO", "linkedin_url": "linkedin.com/in/alice"}]
        self.db.save_contacts(company["id"], contacts)
        
        pending_contacts = self.db.get_pending_contacts(run_id)
        self.assertEqual(len(pending_contacts), 1)
        contact_id = pending_contacts[0]["id"]
        
        # Resolve email
        self.db.update_contact_email(contact_id, "alice@lookalike1.com", 0.95, "resolved")
        
        # Verify run summary
        summary = self.db.get_run_summary(run_id)
        self.assertEqual(summary["total_companies"], 1)
        self.assertEqual(summary["total_contacts"], 1)
        self.assertEqual(summary["total_verified_emails"], 1)
        self.assertEqual(len(summary["samples"]), 1)
        self.assertEqual(summary["samples"][0]["email"], "alice@lookalike1.com")

if __name__ == "__main__":
    unittest.main()
