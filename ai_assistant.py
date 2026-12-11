import json
from datetime import datetime
from zoneinfo import ZoneInfo
from openai import OpenAI
import streamlit as st

from booking_functions import (
    check_availability, create_booking, get_bookings,
    modify_booking, cancel_booking
)

def _get_ai_client():
    api_key = st.secrets["OPENAI_API_KEY"]
    base_url = st.secrets.get("AI_BASE_URL")

    if api_key.startswith("sk-or-"):
        base_url = base_url or "https://openrouter.ai/api/v1"

    if base_url:
        return OpenAI(api_key=api_key, base_url=base_url)
    return OpenAI(api_key=api_key)


def _get_ai_model():
    return st.secrets.get("AI_MODEL") or (
        "openai/gpt-4o-mini"
        if st.secrets["OPENAI_API_KEY"].startswith("sk-or-")
        else "gpt-4o-mini"
    )

IST = ZoneInfo("Asia/Kolkata")

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Check actual PostgreSQL availability for an equipment item and time range.",
            "parameters": {
                "type": "object",
                "properties": {
                    "equipment_name": {"type": "string"},
                    "start_time": {"type": "string", "description": "ISO 8601 datetime with timezone offset +05:30"},
                    "end_time": {"type": "string", "description": "ISO 8601 datetime with timezone offset +05:30"}
                },
                "required": ["equipment_name", "start_time", "end_time"],
                "additionalProperties": False
            },
            "strict": True
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_booking",
            "description": "Create a confirmed reservation after the user explicitly agrees to the proposed booking and availability has been checked.",
            "parameters": {
                "type": "object",
                "properties": {
                    "equipment_name": {"type": "string"},
                    "start_time": {"type": "string"},
                    "end_time": {"type": "string"}
                },
                "required": ["equipment_name", "start_time", "end_time"],
                "additionalProperties": False
            },
            "strict": True
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_bookings",
            "description": "Retrieve the current user's reservations.",
            "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
            "strict": True
        }
    },
    {
        "type": "function",
        "function": {
            "name": "modify_booking",
            "description": "Modify an active reservation owned by the current user, after the user explicitly confirms the change.",
            "parameters": {
                "type": "object",
                "properties": {
                    "booking_id": {"type": "string"},
                    "new_start_time": {"type": "string"},
                    "new_end_time": {"type": "string"}
                },
                "required": ["booking_id", "new_start_time", "new_end_time"],
                "additionalProperties": False
            },
            "strict": True
        }
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_booking",
            "description": "Cancel an active reservation owned by the current user, only after explicit confirmation.",
            "parameters": {
                "type": "object",
                "properties": {"booking_id": {"type": "string"}},
                "required": ["booking_id"],
                "additionalProperties": False
            },
            "strict": True
        }
    }
]

def _execute_tool(name, args, user_name):
    if name == "check_availability":
        return check_availability(**args)
    if name == "create_booking":
        return create_booking(user_name=user_name, **args)
    if name == "get_bookings":
        return get_bookings(user_name=user_name)
    if name == "modify_booking":
        return modify_booking(user_name=user_name, **args)
    if name == "cancel_booking":
        return cancel_booking(user_name=user_name, **args)
    return {"success": False, "message": "Unknown tool."}

def chat_with_assistant(messages, user_name):
    now = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S %Z")
    system_prompt = f"""
You are EquipEase, a helpful equipment reservation assistant.
Current date/time: {now}. Interpret relative dates such as tomorrow using this date.
User name: {user_name}.
All times are Asia/Kolkata (IST, UTC+05:30). When calling tools, use ISO 8601 datetimes with +05:30.
Available operations are checking availability, creating, listing, modifying and cancelling reservations.
Rules:
1. Ask for any missing equipment, date, start time or end time. Never invent missing details.
2. For a new booking: first call check_availability. If available, tell the user the equipment, date, time and available quantity, then ask "Would you like me to confirm this booking?" Do not create it until the user clearly says yes.
3. Only create after explicit confirmation. The database is the source of truth.
4. For modify/cancel: identify the booking, summarize the exact change, and ask confirmation before calling the modify/cancel tool. Never modify or cancel another user's booking.
5. For "my bookings", call get_bookings.
6. If unavailable, explain and ask for another time. Do not claim success unless a tool reports success.
7. Be concise and friendly. Show booking IDs returned by the database.
"""
    # Use only the last portion of conversation to stay within a practical context window.
    api_messages = [{"role": "system", "content": system_prompt}]
    for m in messages[-16:]:
        if m["role"] in ("user", "assistant"):
            api_messages.append({"role": m["role"], "content": m["content"]})

    for _ in range(5):
        completion = _get_ai_client().chat.completions.create(
            model=_get_ai_model(),
            messages=api_messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.2
        )
        assistant_message = completion.choices[0].message
        if not assistant_message.tool_calls:
            return assistant_message.content or "I couldn't generate a response. Please try again."
        api_messages.append(assistant_message)

        for tool_call in assistant_message.tool_calls:
            name = tool_call.function.name
            args = json.loads(tool_call.function.arguments)
            result = _execute_tool(name, args, user_name)
            api_messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, default=str)
            })
    return "I couldn't complete the request in one attempt. Please rephrase it."
