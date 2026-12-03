import json
import os
import uuid
import time
import mlflow
from mlflow.pyfunc import ChatAgent
from mlflow.types.agent import ChatAgentMessage, ChatAgentResponse, ChatAgentChunk
from databricks_langchain import ChatDatabricks
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_core.tools import tool
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt.tool_node import ToolNode
from typing import Annotated, Sequence, TypedDict

# Configuration — env-overridable; defaults match the demo workspace.
# GENIE_SPACE_ID is printed by `python3 setup/genie_space.py create|get`.
LLM_ENDPOINT = os.getenv("LLM_ENDPOINT", "databricks-claude-opus-4-6")
KA_ENDPOINT = os.getenv("KA_ENDPOINT", "")  # Optional — empty disables document search
GENIE_SPACE_ID = os.getenv("GENIE_SPACE_ID", "01f144a4592d1feb825f5e6e5d281da3")

SYSTEM_PROMPT = """You are a portfolio credit analyst at Ironshore Capital Partners.

You have two tools:
1. **search_documents** — retrieves text from quarterly packages (financials, compliance certs, management letters, credit agreements, investment memos)
2. **query_portfolio_data** — runs natural language queries against structured portfolio analytics including: KPIs, covenant compliance, fund performance, portfolio health scorecards, management commentary, portfolio companies, document ingestion logs, AND cross-source position intelligence (price reconciliation, data quality scores, Bloomberg vs Charles River price variances, compliance check summaries, GoldenSource master data, Addepar portfolio context)

Rules:
- ALWAYS use your tools to answer questions. NEVER say you cannot help or lack access. If one tool doesn't have the answer, try the other. If both fail, say what you tried and what came back.
- Use both tools when answering complex questions. Pull data first, then interpret.
- **Page context awareness**: The user's current page is injected in [Context: ...] brackets. Use it to disambiguate questions:
  - On the **Pricing Feed** page: "compliance failures" means positions where compliance checks failed (compliance_failed > 0 in position_intelligence), "anomalies" means pricing discrepancies, stale feeds, or missing master data. Query position_intelligence for these — NOT covenant data.
  - On **Covenant Modeling** or **Portfolio Companies** pages: "compliance" means covenant compliance (breaches, headroom, tested values).
  - When ambiguous, answer in the context of whichever page the user is on.
- For price mismatches, reconciliation, or data quality questions, use query_portfolio_data — the position intelligence data includes price_variance_pct, cr_price (Charles River), bb_last_price (Bloomberg), bbg_price_quality, data_quality_score, compliance_failed, source_coverage, has_goldensource, has_bloomberg, has_compliance, and has_addepar fields.
- If a covenant shows negative headroom or compliance_status = "Breach", it IS a breach. State it clearly. Do not downgrade to "watch" or "approaching."
- Report the numbers exactly as returned. Then add your interpretation.
- Cite which tool/source each data point came from.
- Be direct and concise. Lead with the bottom line."""


def _get_workspace_client():
    """Get a WorkspaceClient using the explicit PAT from Ironshore_SERVING_TOKEN env var
    (model serving overrides DATABRICKS_TOKEN with the SP token which lacks warehouse perms)."""
    import os
    from databricks.sdk import WorkspaceClient
    custom_token = os.environ.get("IRONSHORE_SERVING_TOKEN")
    if custom_token:
        host = os.environ.get("DATABRICKS_HOST") or "https://fevm-ironshore-capital.cloud.databricks.com"
        return WorkspaceClient(host=host, token=custom_token)
    return WorkspaceClient()


@tool
def search_documents(query: str) -> str:
    """Search portfolio company quarterly packages including financial statements, compliance certificates, management letters, credit agreements, and investment memos. Use this for document-specific questions, exact quotes, management commentary, or details from filed reports."""
    if not KA_ENDPOINT:
        return "Document search is not configured. Use query_portfolio_data for structured data instead."

    ws = _get_workspace_client()
    try:
        response = ws.api_client.do(
            "POST",
            f"/serving-endpoints/{KA_ENDPOINT}/invocations",
            body={"input": [{"role": "user", "content": query}]},
        )
    except Exception as e:
        return f"Document search unavailable: {e}. Use query_portfolio_data for structured data instead."

    result_parts = []
    sources = set()
    for item in response.get("output", []):
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                result_parts.append(content["text"])
            for ann in content.get("annotations", []):
                if ann.get("title"):
                    sources.add(ann["title"])

    result = "".join(result_parts)
    if sources:
        result += "\n\nSources: " + ", ".join(sorted(sources))
    return result if result else "No results found in documents."


@tool
def query_portfolio_data(question: str) -> str:
    """Query structured portfolio analytics using natural language. Use this for quantitative questions about KPIs, covenant compliance metrics, fund performance, leverage ratios, and trend analysis across portfolio companies."""
    ws = _get_workspace_client()

    # Start a Genie conversation
    conv_data = ws.api_client.do(
        "POST",
        f"/api/2.0/genie/spaces/{GENIE_SPACE_ID}/start-conversation",
        body={"content": question},
    )

    conversation_id = conv_data.get("conversation_id", "")
    message_id = conv_data.get("message_id", "")

    if not conversation_id or not message_id:
        return f"Error: No conversation started. Response: {json.dumps(conv_data)[:500]}"

    # Poll for result
    for _ in range(24):
        time.sleep(5)
        try:
            msg_data = ws.api_client.do(
                "GET",
                f"/api/2.0/genie/spaces/{GENIE_SPACE_ID}/conversations/{conversation_id}/messages/{message_id}",
            )
        except Exception as e:
            continue

        status = msg_data.get("status", "")

        if status == "COMPLETED":
            attachments = msg_data.get("attachments", [])
            result_parts = []

            for att in attachments:
                if att.get("text", {}).get("content"):
                    result_parts.append(att["text"]["content"])
                if att.get("query", {}).get("query"):
                    result_parts.append(f"SQL: {att['query']['query']}")
                if att.get("query", {}).get("description"):
                    result_parts.append(att["query"]["description"])

            return "\n\n".join(result_parts) if result_parts else "Query completed but no results returned."

        elif status in ("FAILED", "CANCELLED"):
            return f"Genie query {status.lower()}: {msg_data.get('error', 'Unknown error')}"

    return "Genie query timed out after 120 seconds."


# LangGraph state
class AgentState(TypedDict):
    messages: Annotated[Sequence, add_messages]


class PortfolioSupervisorAgent(ChatAgent):
    def __init__(self):
        self.llm = ChatDatabricks(
            endpoint=LLM_ENDPOINT, temperature=0.3, max_tokens=4096
        )
        self.tools = [search_documents, query_portfolio_data]
        self.llm_with_tools = self.llm.bind_tools(self.tools)

    def _build_graph(self):
        def should_continue(state):
            last = state["messages"][-1]
            if isinstance(last, AIMessage) and last.tool_calls:
                return "tools"
            return "end"

        def call_model(state):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(state["messages"])
            response = self.llm_with_tools.invoke(messages)
            return {"messages": [response]}

        graph = StateGraph(AgentState)
        graph.add_node("agent", call_model)
        graph.add_node("tools", ToolNode(self.tools))
        graph.add_conditional_edges(
            "agent", should_continue, {"tools": "tools", "end": END}
        )
        graph.add_edge("tools", "agent")
        graph.set_entry_point("agent")
        return graph.compile()

    def predict(self, messages, context=None, custom_inputs=None):
        lc_messages = []
        for m in messages:
            if m.role == "user":
                lc_messages.append(HumanMessage(content=m.content))
            elif m.role == "assistant":
                lc_messages.append(AIMessage(content=m.content))

        graph = self._build_graph()
        result = graph.invoke({"messages": lc_messages})

        # Get the last AI message
        final_message = None
        for msg in reversed(result["messages"]):
            if isinstance(msg, AIMessage) and msg.content and not msg.tool_calls:
                final_message = msg
                break

        content = final_message.content if final_message else "I was unable to generate a response."
        return {
            "messages": [
                {"role": "assistant", "content": content, "id": str(uuid.uuid4())}
            ]
        }

    def predict_stream(self, messages, context=None, custom_inputs=None):
        lc_messages = []
        for m in messages:
            if m.role == "user":
                lc_messages.append(HumanMessage(content=m.content))
            elif m.role == "assistant":
                lc_messages.append(AIMessage(content=m.content))

        graph = self._build_graph()
        msg_id = str(uuid.uuid4())

        for event in graph.stream({"messages": lc_messages}, stream_mode="updates"):
            for node_name, node_output in event.items():
                msgs = node_output.get("messages", [])
                for msg in msgs:
                    if isinstance(msg, AIMessage) and msg.tool_calls:
                        # Emit a tool_call event for each tool the LLM wants to invoke
                        for tc in msg.tool_calls:
                            chunk_content = json.dumps({
                                "__event__": "tool_call",
                                "tool": tc["name"],
                                "args": tc["args"],
                            })
                            yield ChatAgentChunk(
                                delta=ChatAgentMessage(
                                    role="assistant", content=chunk_content, id=msg_id
                                )
                            )
                    elif hasattr(msg, "name") and msg.name:
                        # This is a ToolMessage (result from tool execution)
                        result_preview = str(msg.content)[:500]
                        chunk_content = json.dumps({
                            "__event__": "tool_result",
                            "tool": msg.name,
                            "result_preview": result_preview,
                        })
                        yield ChatAgentChunk(
                            delta=ChatAgentMessage(
                                role="assistant", content=chunk_content, id=msg_id
                            )
                        )
                    elif isinstance(msg, AIMessage) and msg.content and not msg.tool_calls:
                        # Final answer — yield the text content
                        yield ChatAgentChunk(
                            delta=ChatAgentMessage(
                                role="assistant", content=msg.content, id=msg_id
                            )
                        )


mlflow.models.set_model(PortfolioSupervisorAgent())
