from decimal import Decimal
from django.db.models import Sum

from accounting.models import RecognizedRevenue, DeferredRevenue, AgentCommission, ExpenseEntry
from payments.models import Refund
from operations.models import Booking

from .openai_client import get_openai_client


def build_report_summary_data(report_type, user):
    report_type = (report_type or '').upper()

    data = {
        'report_type': report_type,
    }

    if report_type == 'PROFIT_LOSS':
        revenue = RecognizedRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        expenses = ExpenseEntry.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        commission = AgentCommission.objects.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
        refunds = Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')
        net_profit = revenue - expenses - commission - refunds

        data.update({
            'recognized_revenue': str(revenue),
            'expenses': str(expenses),
            'commission': str(commission),
            'refunds': str(refunds),
            'net_profit': str(net_profit),
        })

    elif report_type == 'REFUND':
        data.update({
            'refund_total': str(Refund.objects.aggregate(total=Sum('refund_amount'))['total'] or Decimal('0.00')),
            'refund_count': Refund.objects.count(),
        })

    elif report_type == 'DEFERRED_REVENUE':
        data.update({
            'deferred_total': str(DeferredRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')),
        })

    elif report_type == 'RECOGNIZED_REVENUE':
        data.update({
            'recognized_total': str(RecognizedRevenue.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')),
        })

    elif report_type == 'AGENT_PERFORMANCE':
        data.update({
            'agent_count': Booking.objects.values('agent').distinct().count(),
            'booking_count': Booking.objects.count(),
            'commission_total': str(AgentCommission.objects.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')),
        })

    return data


def generate_ai_report_summary(report_type, user):
    data = build_report_summary_data(report_type, user)

    system_prompt = """
You are a financial and business analyst for an airline ERP.
Summarize the provided report data in plain English.
Give:
1. a short summary,
2. one concern if any,
3. one recommendation.
Keep it concise.
"""

    user_prompt = f"""
User role: {user.user_profile.role}
Report data: {data}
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