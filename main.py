from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastmcp import FastMCP
from backend.app.api.endpoints import trash, calendars
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Nexus Waste Management API")

# CORS Setup
origins = [
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize FastMCP server
mcp = FastMCP("nexus-waste-management")

app.include_router(trash.router, prefix="/api/trash", tags=["trash"])
app.include_router(calendars.router, prefix="/api/calendars", tags=["calendars"])


@app.get("/")
def read_root():
    return {"message": "Welcome to Nexus Waste Management API"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
