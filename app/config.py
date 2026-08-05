

from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str
    PAYSTACK_SECRET_KEY: str
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        # This prevents Pydantic from crashing if you have other extra variables
        extra = "ignore" 

settings = Settings()