from typing import Optional
from pydantic import BaseModel, Field, model_validator

class Company(BaseModel):
    name: str = Field(..., description="Company name")
    domain: str = Field(..., description="Company domain")
    industry: Optional[str] = Field(default=None, description="Company industry")
    employee_count: Optional[int] = Field(default=None, description="Employee count")

    @model_validator(mode="before")
    @classmethod
    def clean_and_map_fields(cls, data: any) -> any:
        """Standardizes input fields and cleans domains."""
        if not isinstance(data, dict):
            return data

        # Map typical aliases from Ocean.io response
        if "company_name" in data and "name" not in data:
            data["name"] = data["company_name"]
        if "website" in data and "domain" not in data:
            data["domain"] = data["website"]
        if "industries" in data and "industry" not in data:
            # If it's a list, take the first one; if a string, take it directly
            val = data["industries"]
            if isinstance(val, list) and val:
                data["industry"] = val[0]
            elif isinstance(val, str):
                data["industry"] = val
        if "employeeCount" in data and "employee_count" not in data:
            data["employee_count"] = data["employeeCount"]
        elif "size" in data and "employee_count" not in data:
            # Check if size is an integer or can be parsed
            try:
                data["employee_count"] = int(data["size"])
            except (ValueError, TypeError):
                pass

        # Standardize domain
        if "domain" in data and isinstance(data["domain"], str):
            clean_domain = data["domain"].lower().strip()
            # Remove http/https prefix if present
            if clean_domain.startswith("https://"):
                clean_domain = clean_domain[8:]
            if clean_domain.startswith("http://"):
                clean_domain = clean_domain[7:]
            if clean_domain.startswith("www."):
                clean_domain = clean_domain[4:]
            # Remove any trailing path/slashes
            clean_domain = clean_domain.split("/")[0]
            data["domain"] = clean_domain

        return data
