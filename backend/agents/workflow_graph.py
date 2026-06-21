from typing import TypedDict, Optional
from langgraph.graph import StateGraph, START, END

# Use existing agents
from agents.intent_agent import classify_intent
from agents.priority_agent import classify_priority
from agents.sentiment_agent import analyze_sentiment
from agents.reply_agent import generate_reply

class EmailState(TypedDict):
    email_id: int
    subject: str
    content: str
    sender: str
    
    # Generated fields
    intent: Optional[str]
    priority: Optional[str]
    sentiment: Optional[str]
    suggested_reply: Optional[str]
    confidence: Optional[float]
    reasoning: Optional[str]

def intent_node(state: EmailState):
    data = classify_intent(state["subject"], state["content"])
    return {
        "intent": data.get("category"),
        "confidence": data.get("confidence"),
        "reasoning": data.get("reasoning")
    }

def priority_node(state: EmailState):
    data = classify_priority(state["subject"], state["content"], state.get("intent"))
    return {
        "priority": data.get("category")
    }

def sentiment_node(state: EmailState):
    data = analyze_sentiment(state["subject"], state["content"])
    sentiment = data[0] if isinstance(data, tuple) else data.get("category", "Neutral")
    return {
        "sentiment": sentiment
    }

def reply_node(state: EmailState):
    reply = generate_reply(state["subject"], state["content"], state["intent"], state.get("priority"))
    return {
        "suggested_reply": reply
    }

# Build the Graph
workflow = StateGraph(EmailState)

workflow.add_node("intent_agent", intent_node)
workflow.add_node("priority_agent", priority_node)
workflow.add_node("sentiment_agent", sentiment_node)
workflow.add_node("reply_agent", reply_node)

workflow.add_edge(START, "intent_agent")
workflow.add_edge("intent_agent", "priority_agent")
workflow.add_edge("priority_agent", "sentiment_agent")
workflow.add_edge("sentiment_agent", "reply_agent")
workflow.add_edge("reply_agent", END)

email_graph = workflow.compile()
