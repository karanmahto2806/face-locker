import os

class Config:
    SECRET_KEY = 'your-secret-key-change-in-production'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///locker.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_EXPIRY_SECONDS = 300   # 5 minutes