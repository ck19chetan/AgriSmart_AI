import os
class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-this-before-deployment")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
