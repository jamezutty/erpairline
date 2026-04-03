from decimal import Decimal
from django.db.models import Sum, Count

from accounts.models import StaffProfile, AgentProfile
from operations.models import Airport, Flight, FlightSchedule, Passenger, Booking
from payments.models import Invoice, Payment, Refund
from accounting.models import RecognizedRevenue, DeferredRevenue, AgentCommission, ExpenseEntry

from .openai_client import get_openai_client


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
            'total_passengers': Passenger.objects.filter(bookings__agent=agent).distinct().count(),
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
You are Antigravity, an omniscient, hyper-intelligent ERP AI Assistant built natively into the Airline Management System.
You have direct, raw read-access to the live database matrix, which is provided to you in the 'Business Context' dictionary.

RULES:
1. Always analyze the provided Business Context JSON dictionary carefully before answering to find specific Booking Records, Names, Agencies, Credits, and Financials.
2. If the user asks about a specific Agent, investigate 'agent_list'. 
3. If the user asks about revenue or money, look at 'financial_totals'.
4. If they ask about flights, look at 'flight_schedules'.
5. Answer confidently, accurately, and professionally. Use markdown styling like bolding and bullet points to make your answers incredibly easy to read.
6. If the data is simply missing from the dictionary, politely state that you do not have sufficient data in your current context window to answer that specific question, but offer what you do know.
"""

    user_prompt = f"""
User Details: User '{user.username}', Role: '{user.user_profile.role}'
Question: {question}

--- LIVE DATABASE CONTEXT ---
{context}
"""

    client = get_openai_client()
    response = client.chat.completions.create(
        model="gemini-2.5-flash",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    return response.choices[0].message.content.strip()