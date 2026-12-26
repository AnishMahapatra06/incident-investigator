"""LangGraph agent: investigate with MCP tools, then write a structured diagnosis."""
import asyncio
import os
import sys
import time
from typing import Literal

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from psycopg.types.json import Jsonb
from pydantic import BaseModel
from langchain_core.callbacks import UsageMetadataCallbackHandler

from app.db import connect

load_dotenv()

class Diagnosis(BaseModel):
    root_cause: Literal["bad_deploy", "memory_leak", "traffic_spike", "database_slowdown", "dependency_outage", "unknown"]
    evidence: list[str]
    proposed_fix: str

class State(MessagesState):
    diagnosis: dict

PROMPT = "You investigate server incidents. Use the tools to check metrics, logs, deployments and runbooks. Base every claim on tool output. A deployment long before the incident is not evidence."

if os.getenv("PROMPT_VERSION", "v2") == "v2":
    PROMPT += " A recent deployment is only a suspect. Blame it only if the metrics and logs show what a bad release would cause, such as new errors or exceptions. First check which metrics moved most, and explain any that your cause does not account for."

async def investigate(job_id: int) -> dict:
    client = MultiServerMCPClient({"incident": {"command": sys.executable, "args": ["-m", "app.mcp_server"], "transport": "stdio", "env": dict(os.environ)}})
    tools = await client.get_tools()
    llm = ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"), timeout=60, max_retries=2)

    async def think(state: State):
        return {"messages": [await llm.bind_tools(tools).ainvoke([("system", PROMPT)] + state["messages"])]}

    async def report(state: State):
        ask = ("user", "Now give the final diagnosis.")
        result = await llm.with_structured_output(Diagnosis).ainvoke([("system", PROMPT)] + state["messages"] + [ask])
        return {"diagnosis": result.model_dump()}

    graph = StateGraph(State)
    graph.add_node("think", think)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("report", report)
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", tools_condition, {"tools": "tools", END: "report"})
    graph.add_edge("tools", "think")
    graph.add_edge("report", END)

    started = time.time()
    usage = UsageMetadataCallbackHandler()
    state = await graph.compile().ainvoke({"messages": [("user", f"Investigate job {job_id}.")]}, {"recursion_limit": 20, "callbacks": [usage]})
    steps = [call["name"] for m in state["messages"] for call in getattr(m, "tool_calls", [])]
    diagnosis = state["diagnosis"] | {"steps": steps, "seconds": round(time.time() - started, 1)}
    diagnosis["input_tokens"] = sum(u["input_tokens"] for u in usage.usage_metadata.values())
    diagnosis["output_tokens"] = sum(u["output_tokens"] for u in usage.usage_metadata.values())
    with connect() as db:
        db.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS diagnosis JSONB")
        db.execute("UPDATE jobs SET diagnosis=%s WHERE id=%s", (Jsonb(diagnosis), job_id))
    return diagnosis

if __name__ == "__main__":
    print(asyncio.run(investigate(int(sys.argv[1]))))
