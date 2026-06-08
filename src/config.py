import os
from typing import Optional
from pydantic import BaseModel, Field, EmailStr, model_validator
from dotenv import load_dotenv

# Load .env file if it exists
load_dotenv()

class Config(BaseModel):
    ocean_api_key: str = Field(..., alias="OCEAN_API_KEY")
    prospeo_api_key: str = Field(..., alias="PROSPEO_API_KEY")
    eazyreach_api_key: Optional[str] = Field(default=None, alias="EAZYREACH_API_KEY")
    brevo_api_key: str = Field(..., alias="BREVO_API_KEY")
    brevo_sender_email: str = Field(..., alias="BREVO_SENDER_EMAIL")
    brevo_sender_name: str = Field(..., alias="BREVO_SENDER_NAME")

    # Configurable URL endpoints
    ocean_api_url: str = Field(
        default="https://api.ocean.io/v3/search/companies",
        alias="OCEAN_API_URL"
    )
    prospeo_api_url: str = Field(
        default="https://api.prospeo.io/search-person",
        alias="PROSPEO_API_URL"
    )
    prospeo_enrich_api_url: str = Field(
        default="https://api.prospeo.io/enrich-person",
        alias="PROSPEO_ENRICH_API_URL"
    )
    eazyreach_api_url: str = Field(
        default="https://api.eazyreach.app/v1/enrich",
        alias="EAZYREACH_API_URL"
    )
    brevo_api_url: str = Field(
        default="https://api.brevo.com/v3/smtp/email",
        alias="BREVO_API_URL"
    )

    # CLI & Database settings
    database_path: str = Field(default="pipeline_state.db", alias="DATABASE_PATH")
    outreach_delay_seconds: float = Field(default=2.0, alias="OUTREACH_DELAY_SECONDS")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    email_resolver: str = Field(default="prospeo", alias="EMAIL_RESOLVER")

    @model_validator(mode="after")
    def validate_resolver(self) -> "Config":
        resolver = self.email_resolver.lower()
        if resolver == "eazyreach" and not self.eazyreach_api_key:
            raise ValueError("EAZYREACH_API_KEY is required when EMAIL_RESOLVER is set to 'eazyreach'")
        if resolver == "prospeo" and not self.prospeo_api_key:
            raise ValueError("PROSPEO_API_KEY is required when EMAIL_RESOLVER is set to 'prospeo'")
        return self

    @classmethod
    def load_from_env(cls) -> "Config":
        """Loads and validates configuration from environment variables."""
        raw_data = {}
        for field_name, field in cls.model_fields.items():
            # Try to get from environment using alias first, then field name
            env_val = os.getenv(field.alias) if field.alias else None
            if env_val is None:
                env_val = os.getenv(field_name.upper())
            
            # If not found, use default if it exists
            if env_val is not None:
                raw_data[field.alias or field_name] = env_val
            elif field.default is not None and field.default is not ...:
                raw_data[field.alias or field_name] = field.default

        return cls(**raw_data)
