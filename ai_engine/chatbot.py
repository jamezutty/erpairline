from decimal import Decimal
from django.db.models import Sum, Count

from operations.models import Booking
from accounting.models import RecognizedRevenue, DeferredRevenue, AgentCommission, ExpenseEntry
from payments.models import Refund

from .openai_client import get_openai_client


def _collect_context_for_question(user, question):
    text = (question or '').lower()

    context = {}

    if 'revenue' in text:
        context['recognized_revenue'] = str(
            RecognizedRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        )
        context['deferred_revenue'] = str(
            DeferredRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        )

    if 'booking' in text:
        if user.user_profile.role == 'AGENT':
            context['booking_count'] = Booking.objects.filter(
                agent=user.user_profile.agent_profile
            ).count()
        else:
            context['booking_count'] = Booking.objects.count()

    if 'refund' in text:
        if user.user_profile.role == 'AGENT':
            context['refund_total'] = str(
                Refund.objects.filter(
                    booking__agent=user.user_profile.agent_profile
                ).aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')
            )
        else:
            context['refund_total'] = str(
                Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')
            )

    if 'commission' in text:
        if user.user_profile.role == 'AGENT':
            context['commission_total'] = str(
                AgentCommission.objects.filter(
                    agent=user.user_profile.agent_profile
                ).aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
            )
        else:
            context['commission_total'] = str(
                AgentCommission.objects.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
            )

    if 'expense' in text:
        context['expense_total'] = str(
            ExpenseEntry.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        )

    if 'top route' in text or 'best route' in text:
        top_route = RecognizedRevenue.objects.values('route_snapshot').annotate(
            total=Sum('amount')
        ).order_by('-total').first()
        context['top_route'] = top_route or {}

    if 'top agent' in text or 'best agent' in text:
        top_agent = AgentCommission.objects.values('agent__agency_name').annotate(
            total=Sum('commission_amount'),
            bookings=Count('booking')
        ).order_by('-total').first()
        context['top_agent'] = top_agent or {}

    if user.user_profile.role == 'AGENT':
        context['agent_credit_used'] = str(user.user_profile.agent_profile.credit_used)
        context['agent_available_credit'] = str(user.user_profile.agent_profile.available_credit)

    return context


def get_ai_chat_reply(user, question):
    context = _collect_context_for_question(user, question)

    system_prompt = """
You are an ERP AI assistant for an airline booking and accounting system.
Answer only using the provided business context.
Keep answers clear, short, and business-friendly.
If the answer is not in the context, say you do not have enough data.
"""

    user_prompt = f"""
User role: {user.user_profile.role}
Question: {question}

Business context:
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