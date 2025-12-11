from fastapi import FastAPI
from dotenv import load_dotenv
from app.routers.url_router import router

load_dotenv()

app = FastAPI()
app.include_router(router)