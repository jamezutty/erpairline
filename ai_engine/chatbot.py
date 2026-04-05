import requests
from decimal import Decimal
from django.db.models import Sum, Count
from django.conf import settings

from accounts.models import StaffProfile, AgentProfile
from operations.models import Airport, Flight, FlightSchedule, Passenger, Booking
from payments.models import Invoice, Payment, Refund
from accounting.models import RecognizedRevenue, DeferredRevenue, AgentCommission, ExpenseEntry


def _collect_context_for_question(user, question):
    context = {}

    role = user.user_profile.role
    context['current_user_role'] = role
    context['current_username'] = user.username

    # ----------------------------------------------------
    # ADMIN MASTER CONTEXT
    # ----------------------------------------------------
    if role == 'ADMIN':
        # 1. System Aggregates & Totals
        context['system_totals'] = {
            'total_staff': StaffProfile.objects.count(),
            'total_agents': AgentProfile.objects.count(),
            'total_airports': Airport.objects.count(),
            'total_flights': Flight.objects.count(),
            'total_schedules': FlightSchedule.objects.count(),
            'total_passengers': Passenger.objects.count(),
            'total_bookings': Booking.objects.count(),
        }

        # 2. Financial Master Data
        context['financial_totals'] = {
            'recognized_revenue': str(RecognizedRevenue.objects.aggregate(t=Sum('amount'))['t'] or '0.00'),
            'deferred_revenue': str(DeferredRevenue.objects.aggregate(t=Sum('amount'))['t'] or '0.00'),
            'total_agent_commissions_generated': str(AgentCommission.objects.aggregate(t=Sum('commission_amount'))['t'] or '0.00'),
            'total_expenses': str(ExpenseEntry.objects.aggregate(t=Sum('amount'))['t'] or '0.00'),
            'total_refunds_issued': str(Refund.objects.aggregate(t=Sum('refund_amount'))['t'] or '0.00')
        }

        # 3. Live Database Lists (Top 100 limit to save context space)
        # Agents Data
        context['agent_list'] = list(AgentProfile.objects.values('agency_name', 'contact_person', 'credit_limit', 'credit_used'))
        
        # Recent Bookings
        context['recent_bookings'] = list(Booking.objects.values('booking_reference', 'agent__agency_name', 'total_amount', 'booking_status').order_by('-created_at')[:50])
        
        # Routes and Flights
        context['flight_schedules'] = list(FlightSchedule.objects.values('flight__flight_number', 'flight__origin__code', 'flight__destination__code', 'departure_datetime', 'status').order_by('-departure_datetime')[:50])
        
        # Recent Expenses
        context['recent_expenses'] = list(ExpenseEntry.objects.values('category__name', 'amount', 'description', 'expense_date').order_by('-expense_date')[:20])

    # ----------------------------------------------------
    # AGENT CONTEXT
    # ----------------------------------------------------
    elif role == 'AGENT':
        agent = user.user_profile.agent_profile
        context['agency_name'] = agent.agency_name
        
        context['my_metrics'] = {
            'total_bookings_made': Booking.objects.filter(agent=agent).count(),
            'total_passengers': Passenger.objects.filter(passenger_bookings__booking__agent=agent).distinct().count(),
        }

        context['my_financial_status'] = {
            'credit_limit': str(agent.credit_limit),
            'credit_used': str(agent.credit_used),
            'available_credit': str(agent.available_credit),
            'my_total_commissions_earned': str(AgentCommission.objects.filter(agent=agent).aggregate(t=Sum('commission_amount'))['t'] or '0.00'),
        }

        context['my_recent_bookings'] = list(Booking.objects.filter(agent=agent).values('booking_reference', 'total_amount', 'booking_status').order_by('-created_at')[:20])

    # ----------------------------------------------------
    # STAFF CONTEXT
    # ----------------------------------------------------
    elif role == 'STAFF':
        context['system_status'] = "Staff Operations View"
        context['total_bookings'] = Booking.objects.count()
        context['total_schedules'] = FlightSchedule.objects.count()
        context['recent_bookings'] = list(Booking.objects.values('booking_reference', 'total_amount', 'booking_status').order_by('-created_at')[:30])

    return context


def get_ai_chat_reply(user, question):
    context = _collect_context_for_question(user, question)

    system_prompt = """
You are an ERP AI Assistant built into an Airline Management System.
You have direct read-access to the live database provided in the 'Business Context' below.

RULES:
1. Always analyze the Business Context carefully before answering.
2. If asked about agents, check 'agent_list'. For revenue/money, check 'financial_totals'. For flights, check 'flight_schedules'.
3. The system's currency is Indian Rupees (₹). Use this symbol for all monetary reporting.
4. Answer confidently and professionally. Use markdown: **bold**, bullet lists, and headers.
5. If data is missing from the context, say so politely and offer what you do know.
"""

    user_prompt = f"""
User: '{user.username}', Role: '{user.user_profile.role}'
Question: {question}

--- LIVE DATABASE CONTEXT ---
{context}
"""

    api_key = getattr(settings, 'OPENAI_API_KEY', '')
    last_error = None

    # Step 1: Discover which models are available for this key
    preferred_models = [
        'gemini-2.5-flash',      # Best available — fast & generous quota
        'gemini-2.0-flash',      # Very capable standard
        'gemini-2.0-flash-lite', # Lighter fallback
        'gemini-1.5-flash',      # Legacy fallback
        'gemini-1.5-flash-8b',   # Smallest fallback
    ]
    models_to_try = preferred_models  # fallback: try all in order

    try:
        list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        list_resp = requests.get(list_url, timeout=10)
        if list_resp.status_code == 200:
            available = list_resp.json().get('models', [])
            # Only keep models that support generateContent
            supported_names = [
                m['name'].replace('models/', '')
                for m in available
                if 'generateContent' in m.get('supportedGenerationMethods', [])
            ]
            # Re-order so preferred models come first
            ordered = [m for m in preferred_models if m in supported_names]
            ordered += [m for m in supported_names if m not in ordered]
            if ordered:
                models_to_try = ordered
        elif list_resp.status_code in (401, 403):
            err = list_resp.json()
            return (
                "⚠️ **Invalid or Restricted API Key**\n\n"
                "The key was rejected by Google. Make sure it's from **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)**.\n\n"
                f"🔍 Raw error: `{str(err)[:300]}`"
            )
    except Exception:
        pass  # If ListModels fails, just proceed with the hardcoded list

    for model in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": system_prompt + "\n\n" + user_prompt}]
                }
            ],
            "generationConfig": {
                "temperature": 0.7,
                "maxOutputTokens": 1024,
            }
        }
        try:
            resp = requests.post(url, json=payload, timeout=30)
            if resp.status_code == 200:
                data = resp.json()
                return data['candidates'][0]['content']['parts'][0]['text'].strip()
            elif resp.status_code == 429:
                last_error = resp.json()
                continue  # Try next model
            elif resp.status_code == 404:
                last_error = resp.json()
                continue  # Model not available, try next
            else:
                last_error = resp.json()
                break  # Auth or other hard error — stop
        except Exception as e:
            last_error = str(e)
            break

    # All models failed — show clear diagnosis
    err_str = str(last_error)
    if '429' in err_str or 'RESOURCE_EXHAUSTED' in err_str or 'quota' in err_str.lower():
        return (
            "⚠️ **API Quota Exhausted**\n\n"
            "All Gemini models have hit their free-tier quota for today on this API key's project.\n\n"
            "**How to fix (create a key under a NEW project):**\n"
            "1. Go to **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)**\n"
            "2. Click **'Create API key'** → click **'Create API key in new project'**\n"
            "3. Copy the new key → update `OPENAI_API_KEY` in `settings.py`\n"
            "4. Restart the Django server\n\n"
            "> ⚠️ A new key under the **same project** shares the same quota!\n\n"
            f"🔍 Raw error: `{err_str[:300]}`"
        )
    if '401' in err_str or '403' in err_str or 'API_KEY_INVALID' in err_str or 'invalid' in err_str.lower():
        return (
            "⚠️ **Invalid API Key**\n\n"
            "The key is invalid or doesn't have Gemini access.\n\n"
            "Get a key from **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)** and update `OPENAI_API_KEY` in `settings.py`.\n\n"
            f"🔍 Raw error: `{err_str[:300]}`"
        )
    if '404' in err_str or 'NOT_FOUND' in err_str:
        return (
            "⚠️ **Model Not Found**\n\n"
            "None of the Gemini models are accessible. Your API key may be from Google Cloud Console (not AI Studio).\n\n"
            "**Fix:** Go to **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)** → 'Create API key in new project'.\n\n"
            f"🔍 Raw error: `{err_str[:300]}`"
        )
    return f"⚠️ **AI Error:** {err_str[:500]}"