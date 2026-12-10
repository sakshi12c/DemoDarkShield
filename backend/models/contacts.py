from pydantic import BaseModel, EmailStr, Field, ConfigDict

class ContactMessageIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    subject: str = Field(default="", max_length=150)
    message: str = Field(min_length=1, max_length=1000)
    website: str = Field(default="", max_length=200)  # honeypot: must remain empty
    model_config = ConfigDict(str_strip_whitespace=True)
