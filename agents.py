import asyncio
import json
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import interrupt

from config import get_llm
from mcp_client import current_weather, forecast, list_airlines, list_airports, tavily_search
from state import TravelState

llm = get_llm()


def _llm_text(system: str, prompt: str) -> str:
    response = llm.invoke(
        [
            SystemMessage(content=system),
            HumanMessage(content=prompt),
        ]
    )
    return response.content


def _json_from_llm(text: str) -> dict:
    print("\n========== RAW LLM RESPONSE ==========")
    print(text)
    print("======================================\n")

    start = text.index("{")
    end = text.rindex("}") + 1

    json_text = text[start:end]

    print("\n========== EXTRACTED JSON ==========")
    print(json_text)
    print("====================================\n")

    return json.loads(json_text)


def supervisor_agent(state: TravelState):
    query = state["user_query"]
    guardrail_prompt = f"""
    Determine whether the following request is a valid travel planning request.

    Return only JSON in this format:

    {{
        "allowed": true,
        "reason": ""
    }}

    User request:
    {query}
    """

    guardrail_raw = _llm_text(
        "You are an input validation guardrail. Return strict JSON only.",
        guardrail_prompt,
    )

    print("\n========== GUARDRAIL RAW RESPONSE ==========")
    print(guardrail_raw)
    print("============================================\n")

    guardrail_result = _json_from_llm(guardrail_raw)

    print("\n========== GUARDRAIL PARSED RESPONSE ==========")
    print(json.dumps(guardrail_result, indent=2))
    print("================================================\n")

    if not guardrail_result.get("allowed", False):
        reason = guardrail_result.get(
            "reason",
            "Request rejected by input guardrail."
        )

        return {
            "selected_agents": [],
            "trip_constraints": {},
            "supervisor_reasoning": reason,
            "final_response": reason,
            "messages": [
                AIMessage(content=f"Guardrail blocked request: {reason}")
            ],
            "llm_calls": state.get("llm_calls", 0) + 1,
        }


    # supervisor logic is starting from here:

    prompt = f"""
You are the supervisor of a real-world multi-agent travel planning system.

Decide which specialist agents are needed for this user request.

Available agents:
- flight_agent: use when flights, airports, airlines, routes, or airfare guidance are needed
- hotel_agent: use when hotels, stays, neighborhoods, or accommodation are needed
- weather_agent: use when weather, climate, season, packing, or forecast is useful
- budget_agent: use when budget, affordability, cost, or price constraints are mentioned
- itinerary_agent: almost always needed to produce the travel plan

Return only JSON with this schema:
{{
  "selected_agents": ["flight_agent", "hotel_agent", "weather_agent", "budget_agent", "itinerary_agent"],
  "trip_constraints": {{
    "destination": "",
    "origin": "",
    "duration": "",
    "budget": "",
    "travel_style": "",
    "special_preferences": []
  }},
  "reasoning": ""
}}

User request:
{query}
"""

 
    raw = _llm_text(
        "You route work to specialist agents. Return strict JSON only.",
        prompt,
    )

    print("\n========== RAW LLM RESPONSE ==========")
    print(raw)
    print("======================================\n")

    parsed = _json_from_llm(raw)
   
    #parsed = json.loads(raw)
    
    print("\n========== PARSED JSON ==========")
    print(json.dumps(parsed, indent=2))
    print("=================================\n")
    
    '''
    At first glance they look the same, but they're not:

    raw → string returned by the LLM
    parsed → Python dictionary created from that string

    If you really want to demonstrate the difference, add:

    print(type(raw))
    print(type(parsed))
    Output:

    <class 'str'>
    <class 'dict'>
    Yes, you can get output from a string, but it's much harder and less reliable.
    '''
    
    selected = parsed["selected_agents"]    

    return {
        "selected_agents": selected,
        "trip_constraints": parsed["trip_constraints"],
        "supervisor_reasoning": parsed["reasoning"],
        "messages": [AIMessage(content="Supervisor created the agent plan.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


    # Without Guardrail

# def supervisor_agent(state: TravelState):
#     query = state["user_query"]
#     prompt = f"""
# You are the supervisor of a real-world multi-agent travel planning system.

# Decide which specialist agents are needed for this user request.

# Available agents:
# - flight_agent: use when flights, airports, airlines, routes, or airfare guidance are needed
# - hotel_agent: use when hotels, stays, neighborhoods, or accommodation are needed
# - weather_agent: use when weather, climate, season, packing, or forecast is useful
# - budget_agent: use when budget, affordability, cost, or price constraints are mentioned
# - itinerary_agent: almost always needed to produce the travel plan

# Return only JSON with this schema:
# {{
#   "selected_agents": ["flight_agent", "hotel_agent", "weather_agent", "budget_agent", "itinerary_agent"],
#   "trip_constraints": {{
#     "destination": "",
#     "origin": "",
#     "duration": "",
#     "budget": "",
#     "travel_style": "",
#     "special_preferences": []
#   }},
#   "reasoning": ""
# }}

# User request:
# {query}
# """
    
#     raw = _llm_text(
#         "You route work to specialist agents. Return strict JSON only.",
#         prompt,
#     )

#     print("\n========== RAW LLM RESPONSE ==========")
#     print(raw)
#     print("======================================\n")

#     parsed = _json_from_llm(raw)
#     print("\n========== PARSED JSON ==========")
#     print(json.dumps(parsed, indent=2))
#     print("=================================\n")

#     print(type(raw))
#     print(type(parsed))

#     selected = parsed["selected_agents"]       

#     return {
#         "selected_agents": selected,
#         "trip_constraints": parsed["trip_constraints"],
#         "supervisor_reasoning": parsed["reasoning"],
#         "messages": [AIMessage(content="Supervisor created the agent plan.")],
#         "llm_calls": state.get("llm_calls", 0) + 1,
#     }

def flight_agent(state: TravelState):
    query = state["user_query"]
    constraints = state["trip_constraints"]
    destination = constraints["destination"]

    print("\n========== FLIGHT AGENT INPUT ==========")
    print("Query:", query)
    print("Constraints:", constraints)
    print("========================================\n")

    airports = asyncio.run(list_airports(destination, limit=10))
    airlines = asyncio.run(list_airlines("", limit=10))

    print("\n========== AIRPORT MCP DATA ==========")
    print(airports)
    print("======================================\n")

    print("\n========== AIRLINE MCP DATA ==========")
    print(airlines)
    print("======================================\n")

    prompt = f"""
Create flight guidance for this trip.

User request:
{query}

Trip constraints:
{constraints}

Airport MCP data:
{str(airports)[:3000]}

Airline MCP data:
{str(airlines)[:3000]}

Include likely departure/arrival airports, relevant airlines,
estimated duration, fare range, peak season warning,
and booking advice.
"""

    result = _llm_text(
        "You are a flight planning specialist.",
        prompt,
    )

    print("\n========== FLIGHT AGENT OUTPUT ==========")
    print(result)
    print("=========================================\n")

    return {
        "flight_results": result,
        "messages": [AIMessage(content="Flight agent completed.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def hotel_agent(state: TravelState):
    query = f"Best hotels and areas to stay for: {state['user_query']}"

    print("\n========== HOTEL AGENT INPUT ==========")
    print(query)
    print("=======================================\n")

    raw_result = asyncio.run(tavily_search(query))

    # Parse and extract clean snippets to prevent context overflow
    search_snippets = []
    try:
        if isinstance(raw_result, list) and raw_result and "text" in raw_result[0]:
            data = json.loads(raw_result[0]["text"])
            for item in data.get("results", [])[:4]:
                title = item.get("title", "")
                snippet = item.get("content", "")[:250]
                search_snippets.append(f"- **{title}**: {snippet}")
    except Exception:
        pass

    search_text = "\n".join(search_snippets) if search_snippets else str(raw_result)[:2000]

    prompt = f"""
Recommend 3-5 best hotels and areas to stay for this trip based on the search data.

User request:
{state['user_query']}

Trip constraints:
{state.get('trip_constraints', {})}

Search findings:
{search_text}

Provide hotel names, neighborhoods, price vibe, and brief tips. Keep the response concise (under 250 words) and formatted in clean markdown.
"""

    result = _llm_text(
        "You are an accommodation and hotel specialist. Give concise, well-structured recommendations.",
        prompt,
    )

    print("\n========== HOTEL SEARCH RESULT ==========")
    print(result)
    print("=========================================\n")

    return {
        "hotel_results": result,
        "messages": [AIMessage(content="Hotel agent completed.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def weather_agent(state: TravelState):
    constraints = state["trip_constraints"]
    city = constraints["destination"]

    print("\n========== WEATHER AGENT INPUT ==========")
    print("City:", city)
    print("=========================================\n")

    weather_data = asyncio.run(current_weather(city))
    forecast_data = asyncio.run(forecast(city))

    print("\n========== CURRENT WEATHER ==========")
    print(weather_data)
    print("=====================================\n")

    print("\n========== WEATHER FORECAST ==========")
    print(forecast_data)
    print("======================================\n")

    result = f"""
Current weather:
{weather_data}

Forecast:
{forecast_data}
"""

    print("\n========== WEATHER AGENT OUTPUT ==========")
    print(result)
    print("==========================================\n")

    return {
        "weather_results": result,
        "messages": [AIMessage(content="Weather agent completed.")],
    }


def budget_agent(state: TravelState):
    constraints = state.get("trip_constraints", {})
    budget = constraints.get("budget", "the user's budget")
    duration = constraints.get("duration", "the trip duration")

    print("\n========== BUDGET AGENT INPUT ==========")
    print("Trip Constraints:", constraints)
    print("=========================================\n")

    prompt = f"""
You are a practical travel budget analyst. Analyze whether this {duration} trip is realistic for the stated budget: {budget}.

User request:
{state['user_query']}

Constraints:
{constraints}

Flight results:
{state.get('flight_results', '')[:1500]}

Hotel results:
{state.get('hotel_results', '')[:1500]}

Weather results:
{state.get('weather_results', '')[:600]}

STRICT REQUIREMENTS:
1. Estimated Cost Breakdown: Provide a clear breakdown (Flights, Accommodation, Food & Dining, Local Transport, Activities & Sightseeing, Emergency Buffer) in INR and local currency (JPY).
2. Feasibility Verdict: Compare the estimated total with {budget}. Explicitly state if it is within budget.
3. Money-Saving Tips: Provide 3-4 specific, high-impact cost-saving tips for this specific route.
4. Keep the entire response under 250 words. Do NOT generate endless repetitive bullet points.
"""

    result = _llm_text(
        "You are a practical travel budget analyst. Provide clear, realistic, and concise cost assessments.",
        prompt,
    )

    print("\n========== BUDGET AGENT OUTPUT ==========")
    print(result)
    print("=========================================\n")

    return {
        "budget_results": result,
        "messages": [AIMessage(content="Budget agent completed.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def itinerary_agent(state: TravelState):
    constraints = state.get("trip_constraints", {})
    duration = constraints.get("duration", "7 days")

    print("\n========== ITINERARY AGENT INPUT ==========")
    print("Trip Constraints:", constraints)
    print("===========================================\n")

    prompt = f"""
You are an expert itinerary planner. Create a structured, realistic day-by-day travel itinerary for {duration}.

User request:
{state['user_query']}

Trip constraints:
{constraints}

Flight guidance:
{state.get('flight_results', '')[:1500]}

Hotel recommendations:
{state.get('hotel_results', '')[:1500]}

Weather results:
{state.get('weather_results', '')[:600]}

Budget context:
{state.get('budget_results', '')[:1000]}

STRICT REQUIREMENTS:
1. Exact Duration: Cover exactly {duration} (e.g. Day 1 through Day 7). Do NOT generate more or fewer days.
2. Structure each day cleanly:
   ### Day X: [City / Main Focus]
   - **Morning:** [Specific activity or landmark]
   - **Afternoon:** [Sightseeing, lunch, exploration]
   - **Evening:** [Dinner, leisure, or night view]
3. Realistic Flow: Include sensible transit between cities (e.g. Shinkansen/train) and account for arrival/departure.
4. Concise & Non-repetitive: Keep each day focused (under 80 words per day). Never repeat days or loops.
"""

    result = _llm_text(
        "You are an expert itinerary planner. Provide clean, day-by-day travel plans matching the exact requested duration.",
        prompt,
    )

    print("\n========== ITINERARY OUTPUT ==========")
    print(result)
    print("======================================\n")

    approval_request = f"""
Please review this draft travel plan.

{result}

Reply with approval or feedback.
"""

    return {
        "itinerary": result,
        "approval_request": approval_request,
        "messages": [AIMessage(content="Draft itinerary created for human review.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def human_approval_agent(state: TravelState):
    feedback = interrupt(
        {
            "question": "Do you approve this itinerary?",
            "draft_itinerary": state.get("itinerary", ""),
            "approval_request": state.get("approval_request", ""),
            "expected_response": {
                "approved": True,
                "feedback": "Optional feedback for revision",
            },
        }
    )

    approved = feedback["approved"]
    human_feedback = feedback["feedback"]

    return {
        "approved": approved,
        "human_feedback": human_feedback,
        "messages": [AIMessage(content="Human approval step completed.")],
    }


def final_response_agent(state: TravelState):
    constraints = state.get("trip_constraints", {})
    duration = constraints.get("duration", "7 days")
    itinerary = state.get("itinerary", "")[:2500]
    budget_notes = state.get("budget_results", "")[:1000]
    feedback = state.get("human_feedback", "")

    print("\n========== FINAL AGENT INPUT ==========")
    print("Approved:", state.get("approved"))
    print("Feedback:", feedback)
    print("=======================================\n")

    if state.get("approved"):
        prompt = f"""
The user approved this draft itinerary for {duration}.

Produce the final polished travel plan.

Draft itinerary:
{itinerary}

Budget notes:
{budget_notes}

Format with clear Markdown headings, packing/weather tips, and a complete day-by-day breakdown for exactly {duration}.
"""
    else:
        prompt = f"""
The user requested revisions to the draft itinerary.

Original request:
{state['user_query']}

Duration requirement:
Must strictly be {duration}.

Human Feedback / Corrections requested:
{feedback}

Previous draft:
{itinerary}

Budget notes:
{budget_notes}

INSTRUCTIONS:
1. Directly address and fix the human feedback (especially ensure the duration strictly matches {duration}).
2. Generate the revised, complete day-by-day itinerary for exactly {duration}.
3. Keep each day structured with Morning, Afternoon, and Evening.
4. Do NOT output repetitive text, duplicate days, or endless loops.
"""

    result = _llm_text(
        "You produce final user-ready, polished travel plans. Follow user feedback strictly.",
        prompt,
    )

    print("\n========== FINAL RESPONSE ==========")
    print(result)
    print("====================================\n")

    return {
        "final_response": result,
        "messages": [AIMessage(content=result)],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }