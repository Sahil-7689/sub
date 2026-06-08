import os
import sys
from dotenv import load_dotenv

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.config import Config
from src.db import DatabaseManager
from src.clients.brevo_client import BrevoClient
from src.pipeline.outreach import run_outreach

def main():
    load_dotenv()
    
    print("Loading configuration...")
    config = Config.load_from_env()
    
    print("Initializing Database...")
    db = DatabaseManager(config.database_path)
    
    # 1. Create or retrieve the run session
    domain = "test-email-send.com"
    db.reset_run(domain)
    run_id = db.get_or_create_run(domain)
    
    # 2. Save a test company
    companies_payload = [{
        "domain": "test-company.com",
        "name": "Test Company Ltd",
        "industry": "Technology",
        "employee_count": 50
    }]
    db.save_companies(run_id, companies_payload)
    
    # Get the saved company ID
    companies = db.get_companies(run_id)
    company_id = companies[0]["id"]
    
    # 3. Save a test contact with outreach_status='pending' and email resolved
    recipient_email = config.brevo_sender_email  # Sends to vikas@vht2004.com
    print(f"Creating test contact for recipient: {recipient_email}")
    
    contacts_payload = [{
        "full_name": "Vikas Test",
        "job_title": "Founder & CEO",
        "linkedin_url": "https://linkedin.com/in/vikas-test-outreach"
    }]
    db.save_contacts(company_id, contacts_payload)
    
    # Get the contact ID to update the resolved email
    pending_contacts = db.get_pending_contacts(run_id)
    contact_id = pending_contacts[0]["id"]
    
    # Update contact email to resolved and outreach to pending
    db.update_contact_email(contact_id, recipient_email, 1.0, "resolved")
    
    # 4. Initialize real Brevo Client and execute Stage 4 outreach
    print("Initializing Brevo Client...")
    brevo_client = BrevoClient(
        api_key=config.brevo_api_key,
        sender_email=config.brevo_sender_email,
        sender_name=config.brevo_sender_name,
        api_url=config.brevo_api_url
    )
    
    print("Executing Stage 4 (Real Email Outreach)...")
    sent_count = run_outreach(run_id, brevo_client, db, delay_seconds=2.0)
    
    print(f"\nCompleted! Real emails sent: {sent_count}")
    print(f"Please check your inbox/spam folder at {recipient_email} for the test email!")

if __name__ == "__main__":
    main()
