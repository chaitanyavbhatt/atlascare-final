"""
Project AtlasCare by Acme Retail Co. FastAPI application entrypoint
GET /health - returns system health
POST /query routes a end-user/customer message and returns groq agent response along with execution trace.
"""

import logging
import os
import uuid
from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from atlascare.agent import run_agent
from atlascare.logging_config import setup_logging
from atlascare.models import QueryRequest, QueryResponse
from atlascare.tracer import Tracer

setup_logging()
logger = logging.getLogger("atlascare.api")

app = FastAPI(title="Project AtlasCare", version="1.0")

LLM_FALLBACK_REPLY = (
    "I'm sorry, an error occured while handling your request. Please try again in a moment. " 
    "If you wish to contact our support team, please quote reference {trace_id}." 
)

#Extra: Static HTML with minimal CSS and JS for demo UI
@app.get("/")
def index():
    index_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return JSONResponse({"service": "Project AtlasCare", "see": "/docs"})

@app.get("/health")
def health() -> dict:
    return {
        "status": "OK",
        "service": "Project Atlascare",
        "version": "1.0"
    }

@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    #Create a tracer before invoking agent
    tracer = Tracer(trace_id=f"trc-{uuid.uuid4().hex[:8]}", session_id=req.session_id)
    try:
        response_text = run_agent(req.message, req.session_id, tracer)
    except Exception:
        #Unexpected failure, log error and return a user-friendly response.
        logger.exception("request_error", extra={"atlas": {
            "event": "request_error",
            "trace_id": tracer.trace_id,
            "session_id": req.session_id,
        }})
        
        response_text = LLM_FALLBACK_REPLY.format(trace_id=tracer.trace_id)
    return QueryResponse(response=response_text, trace=tracer.to_trace())
