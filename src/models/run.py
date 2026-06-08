from typing import Optional, List
from pydantic import BaseModel, Field
from datetime import datetime

class PipelineRun(BaseModel):
    id: int
    seed_domain: str
    status: str
    created_at: datetime
    updated_at: datetime

class RunSummary(BaseModel):
    seed_company: str
    total_companies_found: int
    total_contacts_found: int
    total_verified_emails_found: int
    sample_contacts: List[dict]
    estimated_emails_to_send: int
