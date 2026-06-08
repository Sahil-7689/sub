from typing import Optional
from pydantic import BaseModel, Field, model_validator, EmailStr

class Contact(BaseModel):
    full_name: str = Field(..., description="Full name of decision maker")
    job_title: str = Field(..., description="Job title")
    linkedin_url: str = Field(..., description="LinkedIn profile URL")
    email: Optional[str] = Field(default=None, description="Resolved work email")
    confidence_score: Optional[float] = Field(default=None, description="Email resolution confidence score")

    @model_validator(mode="before")
    @classmethod
    def clean_and_map_fields(cls, data: any) -> any:
        """Constructs full name and cleans LinkedIn URLs."""
        if not isinstance(data, dict):
            return data

        # Map name components if full_name is missing
        if "full_name" not in data:
            first = data.get("first_name", "").strip()
            last = data.get("last_name", "").strip()
            if first or last:
                data["full_name"] = f"{first} {last}".strip()
            elif "name" in data:
                data["full_name"] = data["name"]

        # Map job title aliases
        if "job_title" not in data:
            if "current_job_title" in data:
                data["job_title"] = data["current_job_title"]
            elif "title" in data:
                data["job_title"] = data["title"]

        # Map LinkedIn URL aliases
        if "linkedin_url" not in data:
            if "linkedin" in data:
                data["linkedin_url"] = data["linkedin"]
            elif "linkedinUrl" in data:
                data["linkedin_url"] = data["linkedinUrl"]

        # Clean and standardize LinkedIn URL
        if "linkedin_url" in data and isinstance(data["linkedin_url"], str):
            url = data["linkedin_url"].strip()
            
            # Ensure it has a protocol
            if not url.startswith("http://") and not url.startswith("https://"):
                url = "https://" + url

            # Ensure it is a valid linkedin URL (we can support basic normalization)
            # e.g., trailing slash cleanup
            if url.endswith("/"):
                url = url[:-1]
                
            data["linkedin_url"] = url

        # Handle Prospeo email field — comes as a dict: {"status": "VERIFIED", "email": "...", "revealed": bool}
        if "email" in data and isinstance(data["email"], dict):
            email_obj = data["email"]
            # Only use the email if it is revealed (not masked with asterisks)
            if email_obj.get("revealed") and email_obj.get("email"):
                data["email"] = email_obj["email"]
            else:
                # Email is masked (e.g., "c*****@miami.edu") — cannot be used
                data["email"] = None

        # Map confidence score aliases
        if "confidence_score" not in data:
            if "confidence" in data:
                try:
                    data["confidence_score"] = float(data["confidence"])
                except (ValueError, TypeError):
                    pass
            elif "score" in data:
                try:
                    data["confidence_score"] = float(data["score"])
                except (ValueError, TypeError):
                    pass

        return data
